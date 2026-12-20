from dataclasses import dataclass, field

from geoprocessor_stac.provider import Provider, ProviderRole, merge_provider_roles


@dataclass(kw_only=True)
class BaseCollectionSettings:  # pylint: disable=too-many-instance-attributes
    """What the user tells us about a dataset, shared by raster and point cloud Collections."""

    collection_id: str
    """the STAC Collection `id`, given with `--collection-id`"""
    region: str
    """`linz:region`, e.g. "wellington", see `HUMAN_READABLE_REGIONS`"""
    lifecycle: str
    linz_slug: str
    producers: list[str] = field(default_factory=list)
    licensors: list[str] = field(default_factory=list)
    geographic_description: str | None = None
    """e.g. "Hutt City", added to the title after the region"""
    add_title_suffix: bool = True
    """add the lifecycle to the title, e.g. "- Draft" for an ongoing dataset"""
    delete_existing_items: bool = False
    """on a re-supply, drop every published Item and keep only the supplied ones"""

    @property
    def providers(self) -> list[Provider]:
        providers: list[Provider] = [
            {"name": "Toitū Te Whenua Land Information New Zealand", "roles": [ProviderRole.HOST, ProviderRole.PROCESSOR]}
        ]
        providers.extend({"name": name, "roles": [ProviderRole.PRODUCER]} for name in self.producers)
        providers.extend({"name": name, "roles": [ProviderRole.LICENSOR]} for name in self.licensors)
        return merge_provider_roles(providers)
