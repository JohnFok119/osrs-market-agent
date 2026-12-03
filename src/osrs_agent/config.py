MODEL = "qwen3:4b"  # picked in agent-v1-C1 (3/3 smoke, tie with llama3.1:8b, smaller wins); see decisions
# Sampling per the Qwen3-4B model card, thinking mode ("DO NOT use greedy decoding"):
# https://huggingface.co/Qwen/Qwen3-4B
TEMPERATURE = 0.6
TOP_P = 0.95
TOP_K = 20
SEED = 42  # fixed seed so local eval runs repeat
