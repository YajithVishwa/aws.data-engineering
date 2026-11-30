"""Split or merge shards with UpdateShardCount, then print parent/child shards.

Usage:  .venv\\Scripts\\python.exe -m src.streaming.kinesis.reshard --target 4
"""
import argparse

from src.streaming.localstack import client
from src.streaming.kinesis.producer import STREAM


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, required=True)
    args = parser.parse_args()

    kinesis = client("kinesis")
    kinesis.update_shard_count(StreamName=STREAM, TargetShardCount=args.target, ScalingType="UNIFORM_SCALING")
    kinesis.get_waiter("stream_exists").wait(StreamName=STREAM)

    for shard in kinesis.list_shards(StreamName=STREAM)["Shards"]:
        hash_range = shard["HashKeyRange"]
        state = "closed" if shard["SequenceNumberRange"].get("EndingSequenceNumber") else "open"
        print(
            f"{shard['ShardId']} {state} parent={shard.get('ParentShardId')} "
            f"hash={hash_range['StartingHashKey'][:6]}..{hash_range['EndingHashKey'][:6]}"
        )


if __name__ == "__main__":
    main()
