from setuptools import setup
from pathlib import Path


setup(
    name="beamng-mod-loader",
    version=Path("version.txt").read_text(encoding="utf-8").strip(),
    description="Gestionnaire de mods BeamNG.drive",
    py_modules=["main"],
    python_requires=">=3.8",
    install_requires=[],
    entry_points={
        "console_scripts": [
            "beamng-mod-loader=main:main",
        ],
    },
)
