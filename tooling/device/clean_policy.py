"""Offline policy for evaluating Haretic clean-install plans on this specific R1.

The input is an ordered sequence of (partition, bytes identical) observations
from a simulated preflight. Never infer equality from a name or firmware label.
"""
from dataclasses import dataclass

BASELINE = (
    "para", "md_udc", "metadata", "userdata", "vendor_boot_a", "init_boot_a",
    "dtbo_a", "super", "vbmeta_a", "lk_a", "logo", "md1img_b", "spmfw_b",
    "scp_b", "sspm_b", "gz_b", "tee_b", "lk_b", "dtbo_b", "vendor_boot_b",
    "init_boot_b", "boot_a", "para",
)
CHANGES = frozenset({"super", "vbmeta_a", "boot_a", "md_udc", "metadata", "userdata", "para"})


@dataclass(frozen=True)
class Observation:
    partition: str
    identical: bool | None


def review(observations):
    """Return the simulated changes only after every protected comparison passes."""
    entries = tuple(observations)
    if tuple(item.partition for item in entries) != BASELINE:
        raise ValueError("Unexpected installer plan")
    for item in entries:
        if item.partition not in CHANGES and item.identical is not True:
            raise ValueError("Protected partition differs or was not checked: " + item.partition)
    return tuple(item.partition for item in entries if item.partition in CHANGES)
