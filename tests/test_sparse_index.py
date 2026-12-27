#!/usr/bin/env python3
"""Sparse index layout tests (scripts/gen_sparse_index.py)."""

import os
import sys
import unittest

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "scripts")
)
import gen_sparse_index as g


class ShardTest(unittest.TestCase):
    def test_shard_rule(self):
        self.assertEqual(g.sparse_relpath("a"),
                         os.path.join("sparse", "1", "a.toml"))
        self.assertEqual(g.sparse_relpath("ab"),
                         os.path.join("sparse", "2", "ab.toml"))
        self.assertEqual(g.sparse_relpath("cli"),
                         os.path.join("sparse", "3", "c", "cli.toml"))
        self.assertEqual(g.sparse_relpath("http"),
                         os.path.join("sparse", "ht", "tp", "http.toml"))
        self.assertEqual(
            g.sparse_relpath("serde"),
            os.path.join("sparse", "se", "rd", "serde.toml"))

    def test_tree_is_fresh(self):
        root = os.path.join(os.path.dirname(__file__), "..")
        self.assertEqual(g.actual_files(root), g.expected_files(root))


if __name__ == "__main__":
    unittest.main()
