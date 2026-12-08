"""Adam with bias-corrected first and second moments."""
import numpy as np


class Adam:
    def __init__(self, learning_rate=0.001, beta1=0.9, beta2=0.999, epsilon=1e-8):
        self.learning_rate = learning_rate
        self.beta1 = beta1
        self.beta2 = beta2
        self.epsilon = epsilon
        self.steps = 0
        self.first = None
        self.second = None

    def step(self, params, grads):
        if self.first is None:
            self.first = {name: np.zeros_like(value) for name, value in params.items()}
            self.second = {name: np.zeros_like(value) for name, value in params.items()}
        self.steps += 1
        correction1 = 1.0 - self.beta1 ** self.steps
        correction2 = 1.0 - self.beta2 ** self.steps
        for name, grad in grads.items():
            self.first[name] = self.beta1 * self.first[name] + (1.0 - self.beta1) * grad
            self.second[name] = self.beta2 * self.second[name] + (1.0 - self.beta2) * grad * grad
            estimate = (self.first[name] / correction1) / (
                np.sqrt(self.second[name] / correction2) + self.epsilon)
            params[name] -= self.learning_rate * estimate


entry = Adam
