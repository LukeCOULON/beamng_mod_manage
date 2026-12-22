from setuptools import setup


setup(
    name="beamng-mod-loader",
    version="1.0.0",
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
