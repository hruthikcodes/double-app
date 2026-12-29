from fastapi.testclient import TestClient

from app.data.geo import CITIES


def test_geo_lookup_is_public(client: TestClient) -> None:
    cities = client.get("/api/v1/geo/cities").json()
    assert len(cities) == len(CITIES)
    hyd = next(c for c in cities if c["name"] == "Hyderabad")
    locs = client.get("/api/v1/geo/localities", params={"city_id": hyd["id"]}).json()
    assert len(locs) == 20
    assert all(loc["city"]["name"] == "Hyderabad" for loc in locs)
    names = [loc["name"] for loc in locs]
    # KPHB after Kondapur, whatever language the database sorts by.
    assert names == sorted(names, key=str.lower)
