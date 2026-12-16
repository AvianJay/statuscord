"""The dashboard shell is served by the API even without Node at runtime."""

from statuscord.api.webapp import BUILD_DIR_ENV


def test_webapp_mounts_only_its_own_routes(client, tmp_path, monkeypatch):
    root = tmp_path / "web"
    monkeypatch.setenv(BUILD_DIR_ENV, str(root))
    assert client.get("/studio").status_code == 503
    assert client.get("/dashboard").headers["cache-control"] == "no-store"
    assert client.get("/healthz").status_code == 200

    assets = root / "_app" / "immutable"
    assets.mkdir(parents=True)
    (assets / "boot.js").write_text("export {};", encoding="utf-8")
    shell = '<script src="/_app/immutable/boot.js"></script>'
    (root / "200.html").write_text(shell, encoding="utf-8")
    for path in ("/dashboard", "/dashboard/profile", "/studio", "/studio/"):
        page = client.get(path)
        assert page.status_code == 200 and page.text == shell
        assert "script-src 'self';" in page.headers["content-security-policy"]
        assert page.headers["cache-control"] == "no-cache"
        assert client.head(path).status_code == 200
    asset = client.get("/_app/immutable/boot.js")
    assert asset.text == "export {};"
    assert asset.headers["content-type"].startswith("text/javascript")
    assert "immutable" in asset.headers["cache-control"]
    assert client.get("/_app/immutable/missing.js").status_code == 404
    assert client.get("/unknown").status_code == 404
    assert client.get("/api/me").status_code == 401
