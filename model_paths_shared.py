"""Shared ComfyUI extra_model_paths.yaml generator & log secret redactor.

Adapted from 9AStudio's storage isolation and diagnostic security boundaries:
- Shares diffusion_models / text_encoders / vae / loras / upscale_models / vosr2 across
  dwbkit/ComfyUI, qwen_comfy, and tela_models without duplicating 15-20 GB weights.
- Redacts Bearer tokens, HuggingFace hf_ tokens, X-BDUB-Token, and API keys from logs.
"""

from __future__ import annotations

import re
from pathlib import Path

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._\-]{8,}"), r"\1[REDACTED]"),
    (re.compile(r"\bhf_[A-Za-z0-9]{12,}\b"), "hf_[REDACTED]"),
    (re.compile(r"(?i)(X-BDUB-Token[\s:=]+)[A-Za-z0-9._\-]{6,}"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(VAST_API_KEY[\s:=]+|HF_TOKEN[\s:=]+|BDUB_API_TOKEN[\s:=]+)[A-Za-z0-9._\-]{6,}"), r"\1[REDACTED]"),
)


def redact_secrets(text: str) -> str:
    """Mask Bearer, HuggingFace, and worker API tokens in diagnostic text/logs."""
    out = str(text or "")
    for pat, repl in _SECRET_PATTERNS:
        out = pat.sub(repl, out)
    return out


def write_shared_model_paths_yaml(worker_root: Path, out_path: Path | None = None) -> Path:
    """Generate a UTF-8 extra_model_paths.yaml linking H3, Qwen, and Tela model directories."""
    root = Path(worker_root).resolve()
    dest = out_path or (root / "shared_model_paths.yaml")
    dest.parent.mkdir(parents=True, exist_ok=True)

    sections: list[str] = ["# Auto-generated shared model paths (zero weight duplication)"]
    candidates = [
        ("vdolab_h3", root / "dwbkit" / "ComfyUI" / "models"),
        ("vdolab_qwen", root / "qwen_comfy" / "models"),
        ("vdolab_tela", root / "tela_models"),
    ]
    for name, base in candidates:
        base_posix = base.as_posix()
        sections.append(
            f"{name}:\n"
            f"  base_path: '{base_posix}'\n"
            f"  diffusion_models: |\n"
            f"    diffusion_models\n"
            f"    unet\n"
            f"  text_encoders: |\n"
            f"    text_encoders\n"
            f"    clip\n"
            f"  vae: vae\n"
            f"  loras: loras\n"
            f"  upscale_models: upscale_models\n"
            f"  vosr2: vosr2\n"
            f"  latent_upscale_models: latent_upscale_models\n"
        )
    dest.write_text("\n".join(sections), encoding="utf-8")
    return dest
