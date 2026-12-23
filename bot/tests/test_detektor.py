"""Detektorning o'zi: haqiqiy model, haqiqiy kadrlar. Kutilgan natija kadrni ko'z bilan ko'rib yozilgan, modeldan ko'chirilmagan."""
import json
import subprocess
import sys

import cv2
import numpy as np
import pytest
from muhit import BACK, BOT

sys.path.insert(0, str(BOT))
from detektor import ASOSIY, ISHONCH, Detektor, ModelXatosi, model_yoli, ustma  # noqa: E402
from tahlil import SINFLAR  # noqa: E402

KADR = BACK / "app" / "demo_media"
HAMMASI = list(SINFLAR)


@pytest.fixture(scope="module")
def d():
    return Detektor()


def kadr(nom, soniya):
    """Videoning shu soniyadagi asl kadri (frames/ dagi rasmlar kichraytirilgan va qayta siqilgan)."""
    c = cv2.VideoCapture(str(KADR / nom / "video.webm"))
    for _ in range(soniya * 12 + 1):
        k = c.read()[1]
    c.release()
    return k


def test_model_sinflari_tahlil_bilan_bir_xil(d):
    assert {i: d.nomlar[i] for i in SINFLAR} == SINFLAR and d.nomi == "yolox_tiny"


@pytest.mark.parametrize("nom,i,odam,transport", [("zal", 35, 2, []), ("zal", 15, 1, []), ("yolak", 14, 3, []), ("yolak", 6, 2, []), ("koridor", 8, 2, []), ("koridor", 16, 3, []), ("hovli", 11, 0, ["car"]), ("hovli", 20, 1, []), ("hovli", 15, 1, ["bicycle"])])
def test_kadrdagi_odam_va_transport_soni(d, nom, i, odam, transport):
    """"zal" kadrlarida burchakda chelak turadi: boshqa nomzod model (D-FINE-N) uni odam deb ko'rsatgani uchun rad etilgan."""
    q = [s for s, _, _ in d(kadr(nom, i), HAMMASI, ISHONCH)]
    assert q.count("person") == odam and [s for s in q if s != "person"] == transport


def test_bosh_kadr_va_shovqinda_hech_narsa_topilmaydi(d):
    r = np.random.default_rng(3)
    for k in (np.zeros((540, 960, 3), np.uint8), np.full((720, 1280, 3), 127, np.uint8), r.integers(0, 255, (540, 960, 3), np.uint8), np.zeros((30, 1200, 3), np.uint8)):
        assert d(k, HAMMASI, 0.5) == []


def test_quti_kadr_ichida_va_takrorlanmaydi(d):
    for nom, i in (("zal", 35), ("yolak", 22), ("hovli", 25), ("koridor", 16)):
        q = d(kadr(nom, i), HAMMASI, 0.3)
        assert q, (nom, i)
        for sinf, ball, (x, y, w, h) in q:
            assert sinf in SINFLAR.values() and 0.3 <= ball <= 1 and x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= 1.0001 and y + h <= 1.0001
        assert all(ustma(a[2], b[2]) <= 0.65 for n, a in enumerate(q) for b in q[n + 1:] if (a[0] == "person") == (b[0] == "person"))
        assert [b for _, b, _ in q] == sorted((b for _, b, _ in q), reverse=True)


def test_kadr_shakli_qutini_siljitmaydi(d):
    """1080p, 4:3 va tik kadr: chetiga qo'shilgan bo'sh joy koordinataga ta'sir qilmasin."""
    k = kadr("zal", 15)
    asl = d(k, [0], ISHONCH)[0][2]
    assert ustma(asl, d(cv2.resize(k, (1920, 1080)), [0], ISHONCH)[0][2]) > 0.9
    h, w = k.shape[:2]
    pastki = cv2.copyMakeBorder(k, 0, w - h, 0, 0, cv2.BORDER_CONSTANT)      # kvadrat kadr
    x, y, bw, bh = d(pastki, [0], 0.5)[0][2]
    assert ustma(asl, (x, y * w / h, bw, bh * w / h)) > 0.85
    tik = k[:, int(w * .1):int(w * .45)]                                     # tik telefon kadri kabi
    x, y, bw, bh = d(tik, [0], 0.5)[0][2]
    e = int(w * .45) - int(w * .1)
    assert ustma(asl, ((x * e + int(w * .1)) / w, y, bw * e / w, bh)) > 0.8


def test_chegara_va_sinf_filtri(d):
    k = kadr("hovli", 25)
    assert {s for s, _, _ in d(k, [0], 0.5)} == {"person"} and {s for s, _, _ in d(k, [2, 7], 0.5)} == {"car"}
    assert len(d(k, HAMMASI, 0.95)) <= len(d(k, HAMMASI, 0.5))


def test_demo_qutilari_shu_modelniki(d):
    """Saytdagi demo qutilar qo'lda chizilmagan: shu modelni shu videoda yurgizsa, aynan shular chiqadi."""
    for nom in ("zal", "yolak", "hovli", "koridor"):
        j = json.loads((KADR / nom / "tracks.json").read_text())
        c = cv2.VideoCapture(str(KADR / nom / "video.webm"))
        assert j["model"] == d.nomi
        for i in range(181):
            k = c.read()[1]
            if i in (60, 120, 180):
                yangi = d(k, HAMMASI, j["confidence"])
                for t in j["frames"][i]:
                    assert any(s == t[1] and abs(p - t[2]) < 0.02 and ustma(b, t[3:7]) > 0.97 for s, p, b in yangi), (nom, i, t)
        c.release()


def test_agpl_kutubxona_qolmagan():
    kod = "import sys; sys.path.insert(0, %r); import detektor, yuboruvchi, tahlil; print([m for m in ('ultralytics', 'torch') if m in sys.modules])" % str(BOT)
    assert subprocess.run([sys.executable, "-c", kod], capture_output=True, text=True, check=True).stdout.strip() == "[]"
    talab = (BOT / "requirements.txt").read_text().lower()
    assert "ultralytics" not in talab and "torch" not in talab and (BOT / "modellar" / "LICENSE").read_text().lstrip().startswith("Apache License")


def test_xato_model_tushunarli_rad_etiladi(tmp_path, monkeypatch, capsys):
    with pytest.raises(ModelXatosi, match="topilmadi"):
        Detektor(tmp_path / "yoq.onnx")
    (tmp_path / "yolov8n.pt").write_bytes(b"bu onnx emas")
    with pytest.raises(ModelXatosi, match="ochib bo'lmadi"):
        Detektor(tmp_path / "yolov8n.pt")
    monkeypatch.setenv("YOLO_MODEL", "yolov8n.pt")       # 2.1 dan qolgan .env
    assert model_yoli() == ASOSIY and "ishlatilmaydi" in capsys.readouterr().out
    monkeypatch.setenv("DETEKTOR_MODEL", str(tmp_path / "x.onnx"))
    assert model_yoli() == tmp_path / "x.onnx"
