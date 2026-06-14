from __future__ import annotations

import argparse

import numpy as np


def patch_numpy_for_imgaug() -> None:
    """Keep imgaug importable with NumPy 2.x without downgrading project deps."""
    if not hasattr(np, "sctypes"):
        np.sctypes = {
            "float": [np.float16, np.float32, np.float64],
            "int": [np.int8, np.int16, np.int32, np.int64],
            "uint": [np.uint8, np.uint16, np.uint32, np.uint64],
            "complex": [np.complex64, np.complex128],
            "others": [np.bool_, np.bytes_, np.str_, np.object_],
        }

    original_fromstring = np.fromstring

    def fromstring_compatible(data, dtype=float, count=-1, *, sep="", like=None):
        if isinstance(data, (bytes, bytearray, memoryview)) and sep == "":
            return np.frombuffer(data, dtype=dtype, count=count)
        return original_fromstring(data, dtype=dtype, count=count, sep=sep, like=like)

    np.fromstring = fromstring_compatible


def main() -> int:
    parser = argparse.ArgumentParser(description="Train VietOCR with NumPy 2.x compatibility patches.")
    parser.add_argument("--config", required=True)
    parser.add_argument("--checkpoint")
    parser.add_argument("--weights")
    parser.add_argument("--save-final", action="store_true")
    args = parser.parse_args()

    patch_numpy_for_imgaug()

    from vietocr.model.trainer import Trainer
    import vietocr.model.trainer as trainer_module
    from vietocr.loader.dataloader import ClusterRandomSampler
    from vietocr.tool.config import Cfg

    class KeepIncompleteClusterRandomSampler(ClusterRandomSampler):
        def __iter__(self):
            batch_lists = []
            for _, cluster_indices in self.data_source.cluster_indices.items():
                if self.shuffle:
                    import random

                    random.shuffle(cluster_indices)
                batches = [
                    cluster_indices[i : i + self.batch_size]
                    for i in range(0, len(cluster_indices), self.batch_size)
                ]
                if self.shuffle:
                    import random

                    random.shuffle(batches)
                batch_lists.append(batches)
            batches = self.flatten_list(batch_lists)
            if self.shuffle:
                import random

                random.shuffle(batches)
            return iter(self.flatten_list(batches))

    trainer_module.ClusterRandomSampler = KeepIncompleteClusterRandomSampler

    config = Cfg.load_config_from_file(args.config)
    trainer = Trainer(config, pretrained=not bool(args.weights))
    if args.weights:
        trainer.load_weights(args.weights)
    elif args.checkpoint:
        trainer.load_checkpoint(args.checkpoint)
    trainer.train()
    if args.save_final:
        trainer.save_weights(config["trainer"]["export"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
