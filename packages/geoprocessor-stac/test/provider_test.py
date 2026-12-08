from geoprocessor_stac.provider import Provider, ProviderRole, merge_provider_roles


def test_merge_provider_roles_merges_same_name() -> None:
    providers: list[Provider] = [
        {"name": "Maxar", "roles": [ProviderRole.PRODUCER]},
        {"name": "Maxar", "roles": [ProviderRole.LICENSOR]},
    ]
    assert merge_provider_roles(providers) == [{"name": "Maxar", "roles": [ProviderRole.PRODUCER, ProviderRole.LICENSOR]}]


def test_merge_provider_roles_keeps_different_names() -> None:
    providers: list[Provider] = [
        {"name": "Maxar", "roles": [ProviderRole.PRODUCER]},
        {"name": "Aerial Surveys", "roles": [ProviderRole.LICENSOR]},
    ]
    assert merge_provider_roles(providers) == providers
