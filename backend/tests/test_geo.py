from fastapi.testclient import TestClient


def test_geo_lookup_is_public(client: TestClient) -> None:
    cities = client.get("/api/v1/geo/cities").json()
    assert len(cities) == 7
    hyd = next(c for c in cities if c["name"] == "Hyderabad")
    locs = client.get("/api/v1/geo/localities", params={"city_id": hyd["id"]}).json()
    assert len(locs) == 20
    assert all(loc["city"]["name"] == "Hyderabad" for loc in locs)
    assert locs == sorted(locs, key=lambda x: x["name"])
