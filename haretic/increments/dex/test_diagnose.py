import unittest

from .diagnose import lambdas, public, rename_hints


def method(n, literal="0x2", flags="private synthetic", proto="()I"):
    return ["", f".method {flags} lambda$run${n}{proto}", "    .registers 1",
            f"    const/4 v0, {literal}", "    return v0", ".end method", ""]


class DiagnoseTest(unittest.TestCase):
    def test_unique_same_body(self):
        old = lambdas(method(1))
        new = lambdas(method(3))
        self.assertEqual(rename_hints(old, new), [["lambda$run$1()I", "lambda$run$3()I"]])
        self.assertEqual(rename_hints(old, old), [])
        self.assertEqual(rename_hints(old, lambdas(method(3) + method(4))), [])

    def test_no_operand_or_signature_erasure(self):
        for changed in (method(3, "0x3"), method(3, flags="public synthetic"),
                        method(3, flags="private"), method(3, proto="(I)I")):
            self.assertEqual(rename_hints(lambdas(method(1)), lambdas(changed)), [])

    def test_protected_public_and_package(self):
        key = "LT;->f:I"
        defs = {"LT;": "1 Ljava/lang/Object; []", key: "4"}
        self.assertTrue(public(defs, key))
        defs["LT;"] = "0 Ljava/lang/Object; []"
        self.assertFalse(public(defs, key))
