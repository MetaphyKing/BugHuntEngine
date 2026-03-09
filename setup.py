from setuptools import setup

setup(
    name="bughuntengine",
    version="1.0.0",
    description="Autonomous 6-Phase Bug Hunt Protocol Runner",
    author="ATLAS (Team Brain) / Logan Smith",
    author_email="logan@metaphy.com",
    py_modules=["bughuntengine"],
    python_requires=">=3.10",
    entry_points={
        "console_scripts": [
            "bughuntengine=bughuntengine:main",
        ]
    },
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],
)
