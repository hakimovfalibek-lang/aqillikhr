"""yolox_tiny_coco.onnx shu yo'l bilan yasalgan. Faqat modelni qayta yasash yoki o'zingiz o'rgatgan YOLOX ni ulash uchun kerak.

    git clone https://github.com/Megvii-BaseDetection/YOLOX && pip install torch torchvision onnx onnxruntime loguru opencv-python pycocotools tabulate psutil tqdm thop
    curl -LO https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.pth
    python eksport.py --kod YOLOX --vazn yolox_tiny.pth --tur tiny --chiqish yolox_tiny_coco.onnx

--tur s: aniqroq, lekin taxminan 1,5 baravar sekin (o'lchov: README.md).
"""
import argparse
import json
import sys
from pathlib import Path

ENI = {"tiny": 0.375, "s": 0.50}
COCO = ("person bicycle car motorcycle airplane bus train truck boat traffic_light fire_hydrant stop_sign parking_meter bench bird cat dog horse sheep cow elephant bear zebra giraffe backpack umbrella handbag tie suitcase frisbee skis snowboard "
        "sports_ball kite baseball_bat baseball_glove skateboard surfboard tennis_racket bottle wine_glass cup fork knife spoon bowl banana apple sandwich orange broccoli carrot hot_dog pizza donut cake chair couch potted_plant bed dining_table toilet "
        "tv laptop mouse remote keyboard cell_phone microwave oven toaster sink refrigerator book clock vase scissors teddy_bear hair_drier toothbrush")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--kod", required=True)
    p.add_argument("--vazn", required=True)
    p.add_argument("--tur", choices=ENI, default="tiny")
    p.add_argument("--chiqish", required=True)
    p.add_argument("--sinflar", default=COCO, help="Bo'sh joy bilan ajratilgan, birinchisi person bo'lsin")
    a = p.parse_args()
    sys.path.insert(0, a.kod)
    import numpy as np
    import onnx
    import onnxruntime as ort
    import torch
    from yolox.models import YOLOPAFPN, YOLOX, YOLOXHead
    from yolox.models.network_blocks import SiLU

    nom, kanal = a.sinflar.split(), [256, 512, 1024]
    m = YOLOX(YOLOPAFPN(0.33, ENI[a.tur], in_channels=kanal), YOLOXHead(len(nom), ENI[a.tur], in_channels=kanal))
    m.load_state_dict(torch.load(a.vazn, map_location="cpu", weights_only=True)["model"], strict=True)
    m.eval()

    def almashtir(x) -> None:                # ONNX da SiLU amali yo'q, sigmoid ko'paytmasi bilan yoziladi
        for n, k in x.named_children():
            setattr(x, n, SiLU()) if isinstance(k, torch.nn.SiLU) else almashtir(k)
    almashtir(m)
    m.head.decode_in_inference = False       # joylashuvni detektor.py hisoblaydi, shunda kadr o'lchami erkin
    x = torch.rand(1, 3, 384, 640) * 255
    torch.onnx.export(m, (x,), a.chiqish, input_names=["images"], output_names=["output"], dynamic_axes={"images": {2: "h", 3: "w"}, "output": {1: "n"}}, opset_version=17, do_constant_folding=True, dynamo=False)
    g = onnx.load(a.chiqish)
    for k, v in {"names": json.dumps(dict(enumerate(nom))), "nomi": f"yolox_{a.tur}", "manba": f"https://github.com/Megvii-BaseDetection/YOLOX 0.1.1rc0, {Path(a.vazn).name}", "litsenziya": "Apache-2.0"}.items():
        g.metadata_props.add(key=k, value=v)
    onnx.checker.check_model(g)
    onnx.save(g, a.chiqish)
    n = ort.InferenceSession(a.chiqish, providers=["CPUExecutionProvider"])
    for h, w in ((384, 640), (640, 640), (640, 384)):
        x = torch.rand(1, 3, h, w) * 255
        with torch.no_grad():
            print(f"{w}x{h}: asl model bilan eng katta farq {float(np.abs(n.run(None, {'images': x.numpy()})[0] - m(x).numpy()).max()):.1e}")


if __name__ == "__main__":
    main()
