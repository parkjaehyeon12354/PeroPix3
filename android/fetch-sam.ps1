# SAM 2.1 small(ONNX)을 models\sam 에 받는다 — 검열이 박스 대신 윤곽대로 가린다 (backend\censorsam.py).
# 출처: Hugging Face onnx-community/sam2.1-hiera-small-ONNX (fp32, 약 184MB). models\sam 은 깃에 안 올라간다.
$ErrorActionPreference = "Stop"
$dst = Join-Path $PSScriptRoot "..\models\sam"
New-Item -ItemType Directory -Force $dst | Out-Null
$base = "https://huggingface.co/onnx-community/sam2.1-hiera-small-ONNX/resolve/main/onnx"
foreach ($f in "vision_encoder.onnx", "vision_encoder.onnx_data",
               "prompt_encoder_mask_decoder.onnx", "prompt_encoder_mask_decoder.onnx_data") {
    Invoke-WebRequest "$base/$f" -OutFile (Join-Path $dst $f)
}
Get-ChildItem $dst
