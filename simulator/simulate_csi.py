import argparse
import numpy as np
import pandas as pd


def generate_csi(mode, rows, output):
    rng = np.random.default_rng(42)

    # 64 CSI subcarriers
    subcarriers = {}

    if mode == "empty":
        # Stable empty-room signal
        for i in range(1, 65):
            subcarriers[f"csi_{i}"] = rng.normal(
                loc=10,
                scale=0.5,
                size=rows
            )

    elif mode == "intrusion":
        # Significantly different signal
        for i in range(1, 65):
            subcarriers[f"csi_{i}"] = rng.normal(
                loc=25,
                scale=3.0,
                size=rows
            )

    else:
        raise ValueError("Mode must be 'empty' or 'intrusion'")

    df = pd.DataFrame(subcarriers)

    # Add metadata columns
    df.insert(
        0,
        "device_id",
        ["ESP32_SIMULATOR"] * rows
    )

    df.insert(
        0,
        "timestamp",
        pd.date_range(
            start="2026-01-01",
            periods=rows,
            freq="s"
        )
    )

    df.to_csv(output, index=False)

    print(f"Generated {mode} CSI data")
    print(f"Rows: {rows}")
    print(f"Output: {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate synthetic CSI data"
    )

    parser.add_argument(
        "mode",
        choices=["empty", "intrusion"]
    )

    parser.add_argument(
        "--rows",
        type=int,
        default=200
    )

    parser.add_argument(
        "--out",
        required=True
    )

    args = parser.parse_args()

    generate_csi(
        args.mode,
        args.rows,
        args.out
    )