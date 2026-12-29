import pytest

from shotrecall_ml import synthetic


@pytest.fixture(scope="session")
def dataset():
    return synthetic.generate(seed=7)
