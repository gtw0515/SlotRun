"""Download and parse the MNIST IDX files into NumPy arrays."""
import gzip
import struct
import urllib.request
from pathlib import Path

import numpy as np

MIRRORS = (
    "https://ossci-datasets.s3.amazonaws.com/mnist",
    "https://storage.googleapis.com/cvdf-datasets/mnist",
)
FILES = (
    "train-images-idx3-ubyte.gz",
    "train-labels-idx1-ubyte.gz",
    "t10k-images-idx3-ubyte.gz",
    "t10k-labels-idx1-ubyte.gz",
)


def _fetch(directory, name):
    path = directory / name
    if path.is_file():
        return path
    errors = []
    for base in MIRRORS:
        try:
            with urllib.request.urlopen(f"{base}/{name}", timeout=120) as response:
                payload = response.read()
        except OSError as exc:
            errors.append(f"{base}: {exc}")
            continue
        path.write_bytes(payload)
        print(f"downloaded {name} ({len(payload)} bytes)")
        return path
    raise RuntimeError("Could not download " + name + "\n" + "\n".join(errors))


def _images(path):
    with gzip.open(path, "rb") as handle:
        magic, count, rows, columns = struct.unpack(">IIII", handle.read(16))
        if magic != 2051:
            raise ValueError(f"Not an MNIST image file: {path}")
        pixels = np.frombuffer(handle.read(), dtype=np.uint8)
    return pixels.reshape(count, rows * columns).astype(np.float32) / 255.0


def _labels(path):
    with gzip.open(path, "rb") as handle:
        magic, count = struct.unpack(">II", handle.read(8))
        if magic != 2049:
            raise ValueError(f"Not an MNIST label file: {path}")
        return np.frombuffer(handle.read(), dtype=np.uint8).astype(np.int64)


def load_mnist(directory, seed):
    """Return train and test arrays, with the training set shuffled once."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    train_images, train_labels, test_images, test_labels = (
        _fetch(directory, name) for name in FILES)
    x_train = _images(train_images)
    y_train = _labels(train_labels)
    x_test = _images(test_images)
    y_test = _labels(test_labels)
    order = np.random.default_rng(seed).permutation(len(x_train))
    return x_train[order], y_train[order], x_test, y_test
