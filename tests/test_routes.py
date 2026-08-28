def test_homepage_is_available(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "开始基础分析" in response.get_data(as_text=True)


def test_homepage_exposes_land_preview_as_separate_action(client):
    """首页必须能直接进入预览，但不能把配地混入普通分析提交。"""
    body = client.get("/").get_data(as_text=True)
    assert 'formaction="/lands/preview"' in body
    assert ">智能自动配地</button>" in body
    assert '<button type="submit">开始基础分析</button>' in body


def test_report_flow_uses_fake_scryfall(client):
    response = client.post("/", data={"commanders": "Krenko, Mob Boss", "decklist": "1 Sol Ring\n1 Arcane Signet\n97 Mountain"})
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Krenko, Mob Boss" in body
    assert "100" in body
    assert "基础合法性检查" in body
    assert "https://cards.example/krenko.jpg" in body
    assert "功能标签统计" in body
    assert "快速法术力" in body
    assert "策划名单" in body


def test_unknown_card_is_shown(client):
    response = client.post("/", data={"commanders": "Krenko, Mob Boss", "decklist": "1 Not A Card"})
    assert "未识别卡牌" in response.get_data(as_text=True)


def test_normal_analysis_never_runs_land_recommender(tmp_path):
    from app import create_app
    from conftest import FakeClient

    calls = {"count": 0}
    def candidate_factory():
        calls["count"] += 1
        return []
    app = create_app({"TESTING": True, "SCRYFALL_CACHE_DIR": str(tmp_path),
                      "SCRYFALL_CLIENT_FACTORY": FakeClient, "LAND_CANDIDATE_FACTORY": candidate_factory})
    response = app.test_client().post("/", data={"commanders": "Krenko, Mob Boss", "decklist": "90 Mountain"})
    assert response.status_code == 200
    assert calls["count"] == 0
    assert 'id="land-plan"' not in response.get_data(as_text=True)


def test_preview_does_not_modify_original_decklist(client):
    original = "1 Sol Ring\n90 Mountain"
    response = client.post("/lands/preview", data={"commanders": "Krenko, Mob Boss", "decklist": original})
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'id="land-plan"' in body
    assert "确认应用" in body
    assert "1 Sol Ring" in body and "90 Mountain" in body
    assert "配地方案已应用" not in body


def test_cancel_is_plain_reanalysis_and_does_not_apply(client):
    original = "1 Sol Ring\n90 Mountain"
    response = client.post("/", data={"commanders": "Krenko, Mob Boss", "decklist": original})
    body = response.get_data(as_text=True)
    assert "配地方案已应用" not in body
    assert "90 Mountain" in body


def test_only_apply_route_writes_recommendations_and_reaches_100(client):
    response = client.post("/lands/apply", data={"commanders": "Krenko, Mob Boss", "decklist": "1 Sol Ring\n90 Mountain"})
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "配地方案已应用" in body
    assert ">100<" in body


def test_candidate_service_failure_produces_no_partial_plan(tmp_path):
    from app import create_app
    from app.integrations.scryfall_client import ScryfallError
    from conftest import FakeClient

    class FailingClient(FakeClient):
        def get_cards(self, names):
            raise ScryfallError("offline")

    app = create_app({"TESTING": True, "SCRYFALL_CACHE_DIR": str(tmp_path), "SCRYFALL_CLIENT_FACTORY": FailingClient})
    response = app.test_client().post("/lands/preview", data={"commanders": "Krenko, Mob Boss", "decklist": "90 Mountain"})
    body = response.get_data(as_text=True)
    assert "候选地数据获取失败" in body
    assert 'formaction="/lands/apply"' not in body


def test_report_css_contains_mobile_layout(client):
    response = client.get("/static/css/style.css")
    assert "@media (max-width:720px)" in response.get_data(as_text=True)


def test_import_only_populates_form_and_does_not_analyze(tmp_path):
    from app import create_app
    from app.models import ImportedDeck
    from conftest import FakeClient

    class Importer:
        def import_url(self, url):
            return ImportedDeck("Moxfield", url, "Test", "Krenko, Mob Boss", "1 Sol Ring\n98 Mountain")

    app = create_app({"TESTING": True, "SCRYFALL_CACHE_DIR": str(tmp_path),
                      "SCRYFALL_CLIENT_FACTORY": FakeClient, "DECK_IMPORTER_FACTORY": Importer})
    web_client = app.test_client()
    body = web_client.post("/import", data={"deck_url": "https://moxfield.com/decks/abc"}).get_data(as_text=True)
    assert "已从 Moxfield 读取" in body
    assert "1 Sol Ring" in body
    assert "关键统计" not in body
    assert '<form method="post" action="/" class="input-grid">' in body

    report = web_client.post("/", data={"commanders": "Krenko, Mob Boss", "decklist": "1 Sol Ring\n98 Mountain"})
    assert report.status_code == 200
    assert "牌组结构概览" in report.get_data(as_text=True)
    assert "仅支持公开的 Moxfield 或 Archidekt" not in report.get_data(as_text=True)


def test_compare_route_and_signed_share_route(client):
    deck = "1 Sol Ring\n98 Mountain"
    response = client.post("/compare", data={
        "left_name": "A", "left_commanders": "Krenko, Mob Boss", "left_decklist": deck,
        "right_name": "B", "right_commanders": "Krenko, Mob Boss", "right_decklist": deck,
    })
    assert response.status_code == 200
    assert "比较结果" in response.get_data(as_text=True)
    shared = client.post("/share", data={"commanders": "Krenko, Mob Boss", "decklist": deck})
    assert shared.status_code == 200
    assert "分享链接已生成" in shared.get_data(as_text=True)


def test_customization_error_is_friendly(client):
    response = client.post("/", data={"commanders": "Krenko, Mob Boss", "decklist": "98 Mountain\n1 Sol Ring",
                                      "custom_config": "bad-json"})
    assert response.status_code == 200
    assert "自定义配置不是有效 JSON" in response.get_data(as_text=True)
