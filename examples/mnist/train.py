"""Train a small MNIST classifier. Launch it with ``slotrun run CONFIG.yaml``."""
import json
import os
import sys
from pathlib import Path

import numpy as np

from src.mnist_data import load_mnist
from slotrun import slot_params, use_slot


def context():
    path = os.environ.get("SLOTRUN_CONFIG")
    if not path:
        sys.exit("This script is meant to run under slotrun; SLOTRUN_CONFIG is unset.")
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def loss_and_gradient(logits, labels):
    shifted = logits - logits.max(axis=1, keepdims=True)
    log_probs = shifted - np.log(np.exp(shifted).sum(axis=1, keepdims=True))
    rows = np.arange(len(labels))
    loss = -log_probs[rows, labels].mean()
    gradient = np.exp(log_probs)
    gradient[rows, labels] -= 1.0
    return float(loss), gradient / len(labels)


def accuracy(model, x, y, batch_size=1024):
    correct = 0
    for start in range(0, len(x), batch_size):
        logits, _ = model.forward(x[start:start + batch_size])
        correct += int((logits.argmax(axis=1) == y[start:start + batch_size]).sum())
    return correct / len(x)


def main():
    context_json = context()
    settings = context_json["params"]
    run_dir = Path(os.environ["SLOTRUN_RUN_DIR"])
    checkpoint_dir = Path(os.environ["SLOTRUN_CKPT_DIR"])
    rng = np.random.default_rng(settings["seed"])

    x_train, y_train, x_test, y_test = load_mnist(
        settings.get("data_dir", "resource/data/mnist"), settings["seed"])

    model = use_slot("model")(x_train.shape[1], 10, rng, **slot_params("model"))
    optimizer = use_slot("optimizer")(**slot_params("optimizer"))

    history = []
    for epoch in range(1, settings["epochs"] + 1):
        order = rng.permutation(len(x_train))
        total = 0.0
        for start in range(0, len(order), settings["batch_size"]):
            rows = order[start:start + settings["batch_size"]]
            logits, cache = model.forward(x_train[rows])
            loss, gradient = loss_and_gradient(logits, y_train[rows])
            optimizer.step(model.params, model.backward(cache, gradient))
            total += loss * len(rows)
        entry = {"epoch": epoch,
                 "train_loss": round(total / len(x_train), 4),
                 "test_accuracy": round(accuracy(model, x_test, y_test), 4)}
        history.append(entry)
        print("epoch {epoch}: train_loss={train_loss} "
              "test_accuracy={test_accuracy}".format(**entry), flush=True)

    np.savez(checkpoint_dir / "model.npz", **model.params)
    metrics = {
        "test_accuracy": history[-1]["test_accuracy"],
        "final_train_loss": history[-1]["train_loss"],
        "epochs": settings["epochs"],
        "model": context_json["slots"]["model"]["variant"],
        "optimizer": context_json["slots"]["optimizer"]["variant"],
        "history": history,
    }
    (run_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
