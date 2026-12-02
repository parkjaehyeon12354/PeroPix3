# SAM 2.1 small(ONNX, int8)을 models\sam 에 받는다 — 검열이 박스 대신 윤곽대로 가린다 (backend\censorsam.py).
# 출처: Hugging Face onnx-community/sam2.1-hiera-small-ONNX (int8, 약 69MB). models\sam 은 깃에 안 올라간다.
# ★int8 로 정했다 (2026-12-02 탭 실측): fp32 보다 탭에서 1.3~1.6배 빠르고 APK 가 115MB 작다. 윤곽 IoU 0.94~1.00.
$ErrorActionPreference = "Stop"
$dst = Join-Path $PSScriptRoot "..\models\sam"
New-Item -ItemType Directory -Force $dst | Out-Null
$base = "https://huggingface.co/onnx-community/sam2.1-hiera-small-ONNX/resolve/main/onnx"
foreach ($f in "vision_encoder_int8.onnx", "vision_encoder_int8.onnx_data",
               "prompt_encoder_mask_decoder_int8.onnx", "prompt_encoder_mask_decoder_int8.onnx_data") {
    Invoke-WebRequest "$base/$f" -OutFile (Join-Path $dst $f)
}
Get-ChildItem $dst
