"""Keep the same pinned model resident across independent paired shards."""
import argparse
from functools import cache
from unittest.mock import patch

from transformers import AutoModelForCausalLM, AutoTokenizer
import run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("shards", nargs="+", type=int)
    args = parser.parse_args()
    load_model = cache(AutoModelForCausalLM.from_pretrained)
    load_tokenizer = cache(AutoTokenizer.from_pretrained)
    with patch.object(AutoModelForCausalLM, "from_pretrained", load_model), \
         patch.object(AutoTokenizer, "from_pretrained", load_tokenizer):
        for shard in args.shards:
            print(f"starting pair {shard}", flush=True)
            run.run(shard)
            print(f"completed pair {shard}", flush=True)


if __name__ == "__main__":
    main()
