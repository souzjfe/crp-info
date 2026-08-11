import asyncio
from fastapi.testclient import TestClient
from main import app
from database import init_db

init_db()
client = TestClient(app)

def test_read_root():
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["api"] == "CRP Info API"
    assert data["modo"] == "on-demand cache"
    assert "estatisticas_cache" in data

def test_cache_stats_and_clear():
    res_stats = client.get("/cache/stats")
    assert res_stats.status_code == 200
    stats = res_stats.json()
    assert "total_cached" in stats

    res_clean = client.delete("/cache/limpar")
    assert res_clean.status_code == 200
    assert res_clean.json()["status"] == "sucesso"

async def main_tests():
    test_read_root()
    test_cache_stats_and_clear()

    res1 = client.get("/consultar?crp=7218&regiao=06")
    assert res1.status_code == 200
    data1 = res1.json()
    assert data1["existe"] is True
    assert data1["fonte"] == "cfp_live"
    assert len(data1["resultados"]) > 0

    res2 = client.get("/consultar?crp=7218&regiao=06")
    assert res2.status_code == 200
    data2 = res2.json()
    assert data2["existe"] is True
    assert data2["fonte"] == "cache"
    assert len(data2["resultados"]) > 0

    print("ALL ON-DEMAND CACHE TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    asyncio.run(main_tests())
