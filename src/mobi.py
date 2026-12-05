import json
import logging
import os
import tempfile
import urllib.parse
from typing import Optional, Dict, Any

import rdflib
import requests
from rdflib import Graph
from requests import RequestException

default_catalogs: str = "http://mobi.com/catalog-local"
default_branch_type: str = "http://mobi.com/ontologies/catalog#Branch"
rest_context: str = "mobirest"

# Log rather than print: with the stdio MCP transport, stdout carries the JSON-RPC stream, so anything printed
# there corrupts the protocol. Logging goes to stderr.
logger = logging.getLogger(__name__)


class MobiClient:
    """
    Represents a client for accessing and interacting with a Mobi API. This class facilitates
    operations such as retrieving records, fetching ontology data, performing entity searches,
    and executing HTTP requests with proper authorization and optional certificate verification.

    Designed to interface with the REST API, this client provides methods that simplify common
    use cases while automatically handling authentication, URL construction, and request execution.
    It can be used to support various catalog-based and ontology-driven workflows.

    :ivar base_url: The base URL for the API endpoint.
    :type base_url: str
    :ivar username: Username for authentication.
    :type username: str
    :ivar password: Password for authentication.
    :type password: str
    :ivar ignore_cert: Whether to ignore SSL certificate verification.
    :type ignore_cert: bool
    """

    def __init__(self, base_url: str, username: str, password: str, ignore_cert: bool = False):
        """
        Initializes the instance with the provided parameters.

        :param base_url: The base URL of the API or system to connect to.
        :param username: The username to authenticate the connection.
        :param password: The password associated with the username for authentication.
        :param ignore_cert: Whether or not to ignore SSL certificate validation. Defaults to False.
        """
        self.base_url: str = base_url
        self.username: str = username
        self.password: str = password
        self.ignore_cert: bool = ignore_cert

    def get_record(self, record_id: str, catalog_id: str = default_catalogs) -> Optional[Dict[Any, Any]]:
        """
        Retrieves a record from the catalog by its identifier.

        Constructs a URL based on the provided `record_id` and `catalog_id` to make
        a GET request to the REST API to fetch the record. The method returns the
        retrieved record as a dictionary or `None` if no record is found.

        :param record_id: The unique identifier of the record to retrieve.
        :type record_id: str
        :param catalog_id: The unique identifier of the catalog to search within.
                           If not provided, defaults to `default_catalogs`.
        :type catalog_id: str
        :return: A dictionary containing the record data if found, otherwise None.
        :rtype: Optional[Dict[Any, Any]]
        """
        url = (f"{self.base_url}/{rest_context}/catalogs/{urllib.parse.quote(catalog_id, safe='')}"
               f"/records/{urllib.parse.quote(record_id, safe='')}")
        return self._make_request(url, "GET")

    def get_ontology_data(self, record_id: str) -> Optional[Dict[Any, Any]]:
        """
        Fetches ontology data for a specific record.

        This method constructs a URL to request ontology data corresponding to
        the provided record ID. It sends a GET request to the URL using the
        internal `_make_request` method and returns the response data if the
        request is successful.

        :param record_id: ID of the ontology record to fetch.
        :type record_id: str
        :return: Ontology data as a dictionary if the request is successful,
            otherwise None.
        :rtype: Optional[Dict[Any, Any]]
        """
        url = f"{self.base_url}/{rest_context}/ontologies/{urllib.parse.quote(record_id, safe='')}"
        return self._make_request(url, "GET")

    def entity_search(self, query: str, catalog_id: str = default_catalogs,
                      offset: int = 0, limit: int = 100, sort: str = "entityName",
                      ascending: bool = True, types: list[str] | None = None,
                      keywords: list[str] | None = None) -> dict:
        """
        Perform a search operation for entities within the specified catalog. This method
        allows filtering through entities using various criteria such as keywords, types,
        and sorting options. It sends a GET request to the appropriate URL and constructs
        the request parameters dynamically based on the provided arguments.

        :param query: Search text or query string for finding entities.
        :type query: str
        :param catalog_id: ID of the catalog to perform the search in. Uses `default_catalogs`
                           if not specified.
        :type catalog_id: str, optional
        :param offset: Offset index for paginated search results. Defaults to 0.
        :type offset: int, optional
        :param limit: Maximum number of entities to return in the search results. Defaults
                      to 100.
        :type limit: int, optional
        :param sort: Field by which to sort the entities. Defaults to "entityName".
        :type sort: str, optional
        :param ascending: Whether to sort in ascending order. Defaults to True.
        :type ascending: bool, optional
        :param types: List of record type IRIs to restrict the search to (the types of the records
                      containing the entities, not of the entities themselves). If None, searches
                      all record types.
        :type types: list[str], optional
        :param keywords: List of keywords to further filter the entities in the search. If None,
                         includes all entities matching the query regardless of keywords.
        :type keywords: list[str], optional
        :return: A dictionary containing the search results for entities that match the
                 search criteria.
        :rtype: dict
        """
        url = f"{self.base_url}/{rest_context}/catalogs/{urllib.parse.quote(catalog_id, safe='')}/entities"
        params = {
            "offset": offset,
            "limit": limit,
            "searchText": query,
            "sort": sort,
            "ascending": ascending,
        }
        # Mobi reads these as repeated query parameters, which is how requests encodes a list
        if types:
            params["type"] = types
        if keywords:
            params["keywords"] = keywords
        # make the request with the constructed parameters
        return self._make_request(url, "GET", params)

    def list_records(self, catalog_id: str = default_catalogs, offset: int = 0, limit: int = 100,
                     keywords: list[str] | None = None, search_text: str | None = None,
                     types: list[str] | None = None) -> dict:
        """
        List records from the specified catalog. This method retrieves a list of
        records based on the provided filter criteria such as pagination offset,
        limit, keywords, search text, or record types.

        :param catalog_id: The identifier of the catalog from which records will
                           be retrieved. Defaults to `default_catalogs`.
        :param offset: The starting point from which records are retrieved
                       (for pagination purposes). Defaults to 0.
        :param limit: The maximum number of records to be fetched. Defaults to 100.
        :param keywords: A list of keywords to filter records by. Defaults to None.
        :param search_text: Text to perform a full-text search on records.
                            Defaults to None.
        :param types: A list of record type IRIs to filter the results.
                      Defaults to None.
        :return: A dictionary containing the retrieved records, filtered
                 according to the specified criteria.
        :rtype: dict
        """
        url = f"{self.base_url}/{rest_context}/catalogs/{urllib.parse.quote(catalog_id, safe='')}/records"
        params: dict = {
            "offset": offset,
            "limit": limit,
        }
        # Mobi reads keywords and type as repeated query parameters, which is how requests encodes a list
        if keywords:
            params["keywords"] = keywords
        if search_text:
            params["searchText"] = search_text
        if types:
            params["type"] = types
        return self._make_request(url, "GET", params)

    def create_branch_on_record(self, record_id: str, title: str, description: str, commit_iri: str,
                                catalog_id: str = default_catalogs, branch_type: str = default_branch_type):
        """
        Creates a branch on a specified record in the catalog. This method allows branching
        off a specific record version, providing flexibility for version management and
        content organization.

        :param record_id: The unique identifier for the record to branch from.
        :type record_id: str
        :param title: The title of the new branch.
        :type title: str
        :param description: A description for the branch providing more context or details.
        :type description: str
        :param commit_iri: The commit identifier associated with the branch creation.
        :type commit_iri: str
        :param catalog_id: The identifier of the catalog where the record resides.
            Defaults to `default_catalogs`.
        :type catalog_id: str, optional
        :param branch_type: The type of branch to be created, usually specifying behavior
            or purpose. Defaults to `default_branch_type`.
        :type branch_type: str, optional
        :return: The IRI of the newly created branch, or None if the request failed.
        :rtype: str | None
        """
        url: str = (f"{self.base_url}/{rest_context}/catalogs/{urllib.parse.quote(catalog_id, safe='')}"
                    f"/records/{urllib.parse.quote(record_id, safe='')}/branches")
        # Mobi expects these as multipart form fields, not query parameters. A (None, value) tuple makes
        # requests send a plain form field while still encoding the body as multipart/form-data.
        form_fields: dict = {
            "type": (None, branch_type),
            "title": (None, title),
            "description": (None, description or ""),
            "commitId": (None, commit_iri),
        }
        return self._make_request(url, "POST", files=form_fields)

    def get_shapes_graph(self, record_id: str, branch_id: str | None = None, commit_id: str | None = None,
                         rdf_format: str = "turtle"):
        """
        Fetches the shapes graph associated with the specified record.

        This method communicates with a REST service to retrieve the shapes graph
        for a specific record. Optionally, it allows filtering by branch ID, commit ID,
        and specifying the preferred RDF format for the response data.

        :param record_id: The unique identifier of the record for which the shapes
            graph is being fetched.
        :type record_id: str
        :param branch_id: The identifier of the specific branch to fetch the shapes
            graph from. Defaults to None.
        :type branch_id: str | None
        :param commit_id: The commit ID for which the shapes graph should be fetched.
            Defaults to None.
        :type commit_id: str | None
        :param rdf_format: The format in which the RDF data should be returned.
            Defaults to "turtle".
        :type rdf_format: str
        :return: The shapes graph serialized in the requested format (a string, unless
            the server answers with JSON), or None if the request failed.
        :rtype: Any
        """
        url = f"{self.base_url}/{rest_context}/shapes-graphs/{urllib.parse.quote(record_id, safe='')}"
        params: dict = {}
        if branch_id:
            params["branchId"] = branch_id
        if commit_id:
            params["commitId"] = commit_id
        if rdf_format:
            params["rdfFormat"] = rdf_format
        return self._make_request(url, "GET", params)

    def create_ontology(self, rdf_string: str, rdf_format: str, title: str, description: str,
                        markdown_description: str | None = None,
                        keywords: list[str] | None = None) -> dict:
        """
        Creates a new ontology by sending a request to a specified URL endpoint. The ontology is created
        using RDF data provided in the input arguments. Additional metadata such as title, description,
        optional markdown description, and keywords can also be supplied.

        The function constructs a request payload and sends it with the RDF content parsed and formatted
        as a TTL file. It uses an HTTP POST method to interact with the external service.

        :param rdf_string: The RDF data to be used for creating the ontology.
        :param rdf_format: The format of the RDF data provided (e.g., "xml", "turtle").
        :param title: The title for the ontology being created.
        :param description: A descriptive text for the ontology.
        :param markdown_description: Optional markdown-formatted description of the ontology.
        :param keywords: Optional list of keywords relevant to the ontology.
        :return: The response of the HTTP POST request made to create the ontology.
        """
        url: str = f"{self.base_url}/{rest_context}/ontologies"

        # Parse RDF and get temporary file path
        ttl_file_path = self._parse_rdf(rdf_string, rdf_format)

        try:
            # Prepare form data
            data = {
                "title": title,
                "description": description
            }

            if markdown_description:
                data["markdown"] = markdown_description
            if keywords:
                # One form field per keyword; a comma-joined string would be stored as a single keyword
                data["keywords"] = keywords

            # Prepare files for multipart upload
            with open(ttl_file_path, 'rb') as ttl_file:
                files = {
                    'file': ('ontology.ttl', ttl_file, 'text/turtle')
                }

                # Make request with multipart form data
                # Important: Do NOT set Content-Type header - let requests handle it automatically
                response = requests.post(
                    url,
                    data=data,
                    files=files,
                    auth=(self.username, self.password),
                    verify=not self.ignore_cert
                )

                # Process response similar to _make_request method
                if response.status_code != 201:
                    raise IOError(f"Error occurred creating ontology: {response.status_code}: "
                                  f"{response.reason} - {response.text[:500]}")
                else:
                    return response.json()
        finally:
            # Clean up temporary file
            try:
                os.unlink(ttl_file_path)
            except OSError:
                pass  # File might already be deleted or not exist

    def _parse_rdf(self, rdf_string: str, rdf_format: str) -> str:
        """
        Parse RDF data and serialize it to a temporary TTL file.

        :param rdf_string: The RDF data as a string
        :param rdf_format: The format of the input RDF data
        :return: Path to the temporary TTL file
        """
        graph: Graph = rdflib.Graph().parse(data=rdf_string, format=rdf_format)

        # Create a temporary file with .ttl extension
        temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.ttl', delete=False)
        temp_file_path = temp_file.name
        temp_file.close()

        # Serialize the graph to the temporary file in Turtle format
        graph.serialize(destination=temp_file_path, format='turtle')
        return temp_file_path

    def _make_request(self, url: str, method: str, params: dict | None = None, body: str | None = None,
                      headers: dict | None = None, files: dict | None = None) -> Any:
        """
        Execute an authenticated HTTP request against the Mobi REST API.

        :param url: The full URL to request.
        :param method: The HTTP method to use.
        :param params: Optional query parameters. List values are sent as repeated parameters.
        :param body: Optional raw request body.
        :param headers: Optional request headers.
        :param files: Optional multipart form parts, in the format accepted by `requests`.
        :return: The parsed JSON for a JSON response, the raw text for any other non-empty response (e.g. an
            RDF serialization or a plain-text IRI), an empty dict for an empty response, or None if the
            request failed.
        """
        try:
            response = requests.request(method, url,
                                        data=body,
                                        headers=headers,
                                        params=params,
                                        files=files,
                                        auth=(self.username, self.password),
                                        verify=not self.ignore_cert)
        except RequestException as e:
            logger.error("Request failed: %s", e)
            return None

        # Check if request was successful
        if not response.ok:
            logger.error("HTTP Error %s: %s - %s", response.status_code, response.reason, response.text[:500])
            return None

        # Check if response has content
        if not response.text.strip():
            logger.warning("Empty response received from %s %s", method, url)
            return {}

        # Several endpoints legitimately answer with something other than JSON (RDF serializations, the IRI of
        # a newly created branch), so hand that content back as text.
        content_type = response.headers.get('content-type', '').lower()
        if 'json' not in content_type:
            return response.text

        try:
            return response.json()
        except json.JSONDecodeError as e:
            logger.error("JSON decode error: %s - %s", e, response.text[:500])
            return None
