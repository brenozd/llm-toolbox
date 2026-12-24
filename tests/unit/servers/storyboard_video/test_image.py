from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def test_image_ships_a_c_compiler():
    """
    A CLI demo may have to compile its sample program inside the exec container (the mint promo
    types `tcc -o leak leak.c` and runs it through mint_loader): the unified media image needs tcc +
    libc6-dev, otherwise that capture fails with `tcc: command not found` and the run cannot be honest.
    """
    df = (ROOT / "docker" / "Dockerfile").read_text()
    joined = df.replace("\\\n", " ")
    apt = [ln for ln in joined.splitlines() if "apt-get install" in ln]
    text = "\n".join(apt)
    assert "tcc" in text and "libc6-dev" in text, "docker/Dockerfile must install tcc and libc6-dev"
    assert "gcc" not in text, "docker/Dockerfile must not install gcc (tcc replaces it)"
