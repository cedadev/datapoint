__author__ = "Daniel Westwood"
__contact__ = "daniel.westwood@stfc.ac.uk"
__copyright__ = "Copyright 2024 United Kingdom Research and Innovation"

import logging
from typing import Union

import pystac_client
import xarray as xr

from ceda_datapoint.mixins import UIMixin
from ceda_datapoint.utils import generate_id, hash_id, logstream, urls

from .cloud import DataPointCluster, DataPointMapper
from .item import DataPointItem

logger = logging.getLogger(__name__)
logger.addHandler(logstream)
logger.propagate = False


class DataPointSearch(UIMixin):
    """
    Search instance created upon searching using the client."""

    def __init__(
        self,
        pystac_search: object,
        mappings: dict = None,
        search_terms: dict = None,
        meta: dict = None,
        parent_id: str = None,
        data_selection: dict = None,
        collections: list = None,
        base_collections: list = None,
        collection_search_q: str = None,
    ) -> None:
        """
        Initialise the search object - used by the DataPointClient
        upon searching.

        :param pystac_search:   (object) The returned search object from pystac_client (to be abstracted).

        :param search_terms:    (dict) The search terms used in the search query.

        :param meta:            (dict) Metadata about the Client (url/organisation etc.)

        :param parent_id:       (str) ID of the parent client.
        """

        self._search_terms = search_terms or {}
        self._data_selection = data_selection or None
        self._meta = meta or None

        self._meta["collection_search_q"] = collection_search_q
        self._meta["base_collections"] = base_collections

        self._mappings = mappings

        self._search = pystac_search
        self._item_set = None

        self._meta["search_terms"] = self._search_terms
        self._meta["collections"] = collections

        self._id = f"{parent_id}-{hash_id(parent_id)}"

    def __str__(self) -> str:
        """
        String representation of this search.
        """

        terms = {k: v for k, v in self._search_terms.items() if k != "query"}

        if "query" in self._search_terms:
            terms["query"] = len(self._search_terms["query"])
        return f"<DataPointSearch: {self._id} ({terms})>"

    def __getitem__(self, index) -> DataPointItem:
        """
        Public method to index the dict of items.

        :param index:       (int|str) The index or ID from which to pull an
            item from the search.
        """

        if not self._item_set:
            self._load_item_set()

        if isinstance(index, str):
            if index not in self._item_set:
                logger.warning(f'Item "{index}" not present in the set of items.')
                return None
            return self._item_set[index]
        elif isinstance(index, int):
            if index > len(self._item_set.keys()):
                logger.warning(
                    f'Could not return item "{index}" from the set '
                    f"of {len(self._item_set)} items."
                )
                return None
            key = list(self._item_set.keys())[index]
            return self._item_set[key]
        else:
            logger.warning(
                f"Unrecognised index type for {index} - "
                f'must be one of ("int","str")'
            )
            return None

    @property
    def items(self) -> dict[str, DataPointItem]:
        """
        Get the set of ``DataPointItem`` objects
        described by this search.
        """

        if not self._item_set:
            self._load_item_set()
        return self._item_set

    @property
    def assets(self) -> dict:
        """
        Get the set of assets under each item in
        this search, returned as a set of nested
        dictionaries.
        """

        if not self._asset_set:
            self._load_asset_set()
        return self._asset_set

    @classmethod
    def help(cls) -> None:
        """Helper function - lists methods that can be utilised for this class"""
        print("DataPointSearch Help:")
        print(" > search.info() - General information about this search")
        print(
            " > search.open_dataset() - Directly open dataset from search based on asset ID"
        )
        print(
            " > search.collect_cloud_assets() - Collect the cloud products into a `cluster`"
        )
        print(
            " > search.display_assets() - List the names of assets for each item in this search"
        )
        print(
            " > search.display_cloud_assets() - List the cloud format types for each item in this search"
        )
        super(DataPointSearch, cls).help(additionals=["items", "assets"])

    def info(self) -> None:
        """
        Provide information about this search
        """
        print(self.__repr__())

    def open_dataset(
        self,
        id: str,
        mode: str = "xarray",
        combine: bool = False,
        priority: list[str] = [],
        mappings: dict = None,
        **kwargs,
    ) -> xr.Dataset:
        """Open a dataset directly from the search result

        :param id:      (str) The ID or index of the dataset in the resulting cluster.

        :param mode:    (str) The type of dataset to be returned, currently only Xarray is supported (0.4.X)

        :param combine: (bool) Combine multiple datasets to a single dataset - not implemented (0.4.X)

        :param priority: (list) Order by which to open a set of datasets.

        """
        if mode != "xarray":
            raise NotImplementedError(
                "No other modes currently implemented than default xarray"
            )
        if combine:
            raise NotImplementedError("Combine method not currently implemented")

        item_id = "-".join(id.split("-")[:-1])
        asset_id = id.split("-")[-1]
        item = self._item_set[item_id]
        return item.open_dataset(asset_id, priority, mappings=mappings, **kwargs)

    def collect_cloud_assets(
        self,
        mode: str = "xarray",
        combine: bool = False,
        priority: list[str] = [],
        show_unreachable: bool = False,
        asset_mappings: dict = None,
        **kwargs,
    ) -> DataPointCluster:
        """
        Open a DataPointCluster object from the cloud assets for
        each item in this search.

        :param mode:    (str) The type of dataset to be returned, currently only Xarray is supported (0.4.X)

        :param combine: (bool) Combine multiple datasets to a single dataset - not implemented (0.4.X)

        :param priority: (list) Order by which to open a set of datasets.

        :param show_unreachable: (bool) Show the hidden assets that DataPoint has determined are currently unreachable.
        """

        if combine:
            raise NotImplementedError('"Combine" feature has not yet been implemented')

        if not self._item_set:
            self._load_item_set(mappings=self._mappings)

        assets = []
        for item in self._item_set.values():
            assets.append(
                item.collect_cloud_assets(
                    priority=priority,
                    show_unreachable=show_unreachable,
                    asset_mappings=asset_mappings,
                )
            )

        return DataPointCluster(assets, meta=self._meta, parent_id=self._id)

    def display_assets(self) -> None:
        """
        Display the number of assets attributed to each item in
        the itemset.
        """

        for item in self.items.values():
            assets = item.get_assets()
            print(item)
            print(" - " + ", ".join(assets.keys()))

    def display_cloud_assets(self) -> None:
        """
        Display the cloud assets attributed to each item in
        the itemset.
        """
        if not self._item_set:
            self._load_item_set()

        for item in self._item_set.values():
            assets = item.list_cloud_formats()
            if not assets:
                print(item)
                print(" <No Cloud Assets>")
            else:
                print(item)
                print(" - " + ", ".join(assets))

    def _load_item_set(self, mappings: dict = None) -> None:
        """
        Load the set of items for this search into
        self-describing DataPointItem instances.
        """

        mappings = mappings or self._mappings

        mapper = None
        if mappings is not None:
            mapper = DataPointMapper(mappings=mappings)

        items = {}
        for item in self._search.items():
            items[item.id] = DataPointItem(
                item,
                meta=self._meta,
                mapper=mapper,
                data_selection=self._data_selection,
            )
        self._item_set = items

    def _load_asset_set(self) -> None:
        """
        Load the set of assets under each item for this
        search as a dictionary
        """
        assets = {}
        for item in self.items.values():
            assets[item.id] = item.get_assets()
        self._asset_set = assets


class DataPointClient(UIMixin):
    """
    Client for searching STAC collections, returns self-describing
    components at all points."""

    def __init__(
        self,
        org: str = "CEDA",
        url: str = None,
        hash_token: str = None,
        mappings: dict = None,
    ) -> None:
        """
        Initialise a DataPointClient. Default organisation/url
        corresponds to CEDA from config information. A hash token
        can be provided for setting the ID (mostly for testing).

        :param org: (str) Organisation with a known API endpoint.

        :param url: (str) Bare API endpoint (outside organisation mapper) to search.

        :param hash_token (str) Token to use when generating IDs for client and other objects.
        """

        if hash_token is None:
            hash_token = generate_id()

        self._url = url

        self._mappings = mappings

        if url and org != "CEDA":
            self._org = org
        elif url:
            self._org = None
        else:
            # Not provided a url so just use the org
            if org not in urls:
                raise ValueError(
                    f'Organisation "{org}" not recognised - please select from '
                    f"{list(urls.keys())}"
                )
            self._url = urls[org]
            self._org = org

        if self._url is None:
            raise ValueError("API URL could not be resolved")
        self._client = pystac_client.Client.open(self._url)

        try:
            self._api_collection_search = self._client.has_conforms_to(
                pystac_client.conformance.ConformanceClasses.COLLECTION_SEARCH
            )
            logger.info(f"Blind collection search enabled for {self._url}")
        except Exception as _:
            logger.info(f"Blind collection search disabled for {self._url}")
            self._api_collection_search = False

        self._meta = {"url": self._url, "organisation": self._org}

        self._id = self._org or ""
        self._id += f"-{hash_id(hash_token)}"

    def __str__(self) -> str:
        """
        String representation of this class.
        """
        return f"<DataPointClient: {self._id}>"

    @classmethod
    def help(cls) -> None:
        """Helper function - lists methods that can be utilised for this class"""
        print("DataPointClient Help:")
        print("Parameters:")
        print(" > org: Organisation (CEDA default)")
        print(" > url: Direct URL to STAC API - default CEDA")
        print(" > mappings: Mapping dict, see documentation for use cases.")
        print("Methods:")
        print(" > client.info() - Get information about this client.")
        print(
            " > client.list_query_terms() - List of queryable terms for a specific collection"
        )
        print(" > client.display_query_terms() - Prints query terms to the terminal.")
        print(
            " > client.list_collections() - Get list of all collections known to this client."
        )
        print(
            " > client.display_collections() - Print collections and their descriptions"
        )
        print(
            " > client.search() - perform a search operation. For example syntax see the documentation."
        )
        print(
            " > client.get_item() - Search all collections (or one named collection) and retrieve an individual DataPointItem by its id"
        )
        super(DataPointClient, cls).help()

    def info(self) -> None:
        """Display information about this class object"""
        print(f"{str(self)}")
        print(f" - Client for DataPoint searches via {self._url}")

    def __getitem__(self, collection: str):
        """
        Public method for getting a collection from this client
        """
        return DataPointSearch(self.search(collections=[collection]))

    def _collection_search(self, q: str) -> list:

        if self._api_collection_search:
            search = self._client.collection_search(q=q)
            return [c.id for c in search.collections()]
        else:
            raise NotImplementedError(
                f"Blind Collection Search not implemented on {self._url}"
            )

    def list_query_terms(self, collection: str) -> Union[list, None]:
        """
        List the possible query terms for all or
        a particular collection.
        """
        dps = self.search(collections=[collection], max_items=1)
        item = dps[0]
        if item is not None:
            return list(item.attributes.keys())
        else:
            logger.warning(f"Collection {collection} returned no search terms.")
            return None

    def display_query_terms(self, collection: str = None) -> None:
        """
        Display query terms for all collections or
        just a specific collection.
        """
        colls = self.list_collections()
        if collection is not None:
            if collection in colls:
                print(f"{collection}: {self.list_query_terms(collection)}")
            else:
                logger.warning(f"Collection {collection} was not found.")
            return
        for coll in colls:
            print(f"{coll}: {self.list_query_terms(coll)}")

    def list_collections(self, parent: str = None) -> list:
        """
        Return a list of the names of collections for this Client
        """
        if parent is None:
            return [coll.id for coll in self._client.get_collections()]
        else:
            return [
                link.href.split("/")[-1]
                for link in self._client.get_collection(parent).get_links()
                if link.rel == "child"
            ]

    def display_collections(self, parent: str = None):
        """
        Display the list of collections with their descriptions"""
        if parent is None:
            for coll in self._client.get_collections():
                print(f"{coll.id}: {coll.description}")

        else:
            pcoll = self._client.get_collection(parent)
            print(f"Collection: {parent}")
            for link in pcoll.get_links():
                if link.rel == "child":
                    print(f" > {link.href.split('/')[-1]}")

    def get_item(
        self,
        id: str,
        collection: str | None = None,
    ) -> DataPointItem:
        """Search all collections (or one named collection) and retrieve an individual DataPointItem by its id"""
        collections = self.list_collections() if collection is None else [collection]
        search = self.search(collections, ids=id, max_items=1)
        return search[id]

    def search(
        self,
        collection_search_q: str | None = None,
        collections: list | None = None,
        mappings: dict | None = None,
        data_selection: dict | None = None,
        apply_search_to_xarray: bool = True,
        **kwargs,
    ) -> DataPointSearch:
        """
        Perform a search operation, creates a ``DataPointSearch``
        object which is also self-describing."""

        mappings = mappings or self._mappings

        base_collections = list(collections)

        if collections:
            collections = self._nested_collections(collections, collection_search_q)
        elif collection_search_q:
            collections = self._collection_search(collection_search_q)
        else:
            raise ValueError(
                'Must provide "Collections" or "Collection Search q" on search.'
            )

        logger.info(f"Searching collections: {collections}")

        search_terms = kwargs
        if not apply_search_to_xarray:
            search_terms = {}

        search = self._client.search(collections=collections, **kwargs)
        return DataPointSearch(
            search,
            collection_search_q=collection_search_q,
            collections=collections,
            base_collections=base_collections,
            search_terms=search_terms,
            meta=self._meta,
            parent_id=self._id,
            mappings=mappings,
            data_selection=data_selection,
        )

    def _nested_collections(self, collections: list, collection_search_q: str):
        """
        Find all nested collections for the set of collections given here.
        """
        collection_set = []
        for coll in collections:
            collection_set += self._find_nested_collections(coll, collection_search_q)

        # Remove duplicates
        return list(set(collection_set))

    def _find_nested_collections(self, collection: str, search_q: str):
        """
        Recursive function to find all nested collections for a specific collection.
        """
        coll_data = self._client.get_collection(collection)

        if search_q:
            kws = search_q.split(" ")[1:]
            mode = search_q.split(" ")[0]

            is_all = True
            is_any = False
            for kw in kws:
                is_all = is_all and kw in coll_data.keywords
                is_any = is_any or kw in coll_data.keywords

            if (mode == "*" and is_all) or (mode == "|" and is_any):
                collections = [collection]
            else:
                collections = []
        else:
            collections = [collection]

        for link in coll_data.links:
            if link.rel == "child":
                if "collections" in link.target:
                    coll = link.target.split("collections/")[-1]
                    collections += self._find_nested_collections(
                        coll, search_q=search_q
                    )
        return collections
