"""Skeleton smoke test: the app factory boots and the home page renders."""


def test_create_app_boots(app):
    assert app.config["TESTING"] is True


def test_home_page_returns_200(client):
    response = client.get("/")
    assert response.status_code == 200
    assert 'lang="uk"' in response.get_data(as_text=True)


def test_unknown_api_route_returns_json_envelope(client):
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "not_found"


def test_upload_page_assets_are_local_and_served(client):
    html = client.get("/upload").get_data(as_text=True)
    for asset in (
        "/static/vendor/pico.min.css",
        "/static/css/app.css",
    ):
        assert f'href="{asset}"' in html
        assert client.get(asset).status_code == 200
    assert client.get("/static/vendor/chart.umd.min.js").status_code == 200
    assert "cdn." not in html  # no external network requests for assets
