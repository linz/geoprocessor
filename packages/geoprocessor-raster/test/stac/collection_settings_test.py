from geoprocessor_raster.stac.collection_settings import RasterCollectionSettings
from pytest_subtests import SubTests


def test_get_providers_default_is_present(fake_collection_settings: RasterCollectionSettings, subtests: SubTests) -> None:
    # given adding a provider
    fake_collection_settings.producers = ["Maxar"]
    providers = fake_collection_settings.providers
    with subtests.test(msg="the default provider is still present"):
        assert {"name": "Toitū Te Whenua Land Information New Zealand", "roles": ["host", "processor"]} in providers
    with subtests.test(msg="the new provider is added"):
        assert {"name": "Maxar", "roles": ["producer"]} in providers


def test_get_providers_not_duplicated(fake_collection_settings: RasterCollectionSettings) -> None:
    fake_collection_settings.producers = ["Toitū Te Whenua Land Information New Zealand"]
    fake_collection_settings.licensors = ["Toitū Te Whenua Land Information New Zealand"]
    providers = fake_collection_settings.providers
    assert len(providers) == 1
    assert providers[0]["name"] == "Toitū Te Whenua Land Information New Zealand"
    assert "host" in providers[0]["roles"]
    assert "processor" in providers[0]["roles"]
    assert "producer" in providers[0]["roles"]
    assert "licensor" in providers[0]["roles"]


def test_get_providers_default_provider_roles_are_kept(
    fake_collection_settings: RasterCollectionSettings, subtests: SubTests
) -> None:
    # given we are adding a non default role to the default provider
    fake_collection_settings.licensors = ["Toitū Te Whenua Land Information New Zealand"]
    fake_collection_settings.producers = ["Maxar"]
    providers = fake_collection_settings.providers
    with subtests.test(msg="it adds the non default role to the existing default role list"):
        assert {
            "name": "Toitū Te Whenua Land Information New Zealand",
            "roles": ["host", "processor", "licensor"],
        } in providers

    with subtests.test(msg="it does not duplicate the default provider"):
        assert {"name": "Toitū Te Whenua Land Information New Zealand", "roles": ["host", "processor"]} not in providers
