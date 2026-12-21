"""LoRA fine-tune for the AutoSRE diagnosis step. Run in a Kaggle notebook (free T4 GPU, internet on).
Setup cell:  !pip -q install -U transformers peft trl datasets bitsandbytes accelerate
Upload results/finetune.jsonl as a Kaggle dataset; set DATA below. Output: ./autosre-lora (adapter).
Then merge + convert to GGUF (llama.cpp convert_hf_to_gguf.py) and `ollama create autosre-sre -f Modelfile`.
Eval: AUTOSRE_MODEL=autosre-sre python harness/run.py --fixer agent."""
import os, json, torch
from datasets import load_dataset
from peft import LoraConfig
from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
from trl import SFTTrainer, SFTConfig

BASE = os.getenv("BASE", "Qwen/Qwen3-1.7B")        # or Qwen/Qwen3-4B
DATA = os.getenv("DATA", "/kaggle/input/autosre-finetune/finetune.jsonl")
tok = AutoTokenizer.from_pretrained(BASE)
model = AutoModelForCausalLM.from_pretrained(
    BASE, torch_dtype=torch.float16, device_map="auto",
    quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.float16, bnb_4bit_quant_type="nf4"))
ds = load_dataset("json", data_files=DATA)["train"].train_test_split(test_size=0.15, seed=0)
cfg = SFTConfig(output_dir="autosre-lora", num_train_epochs=3, per_device_train_batch_size=1, gradient_accumulation_steps=8,
                learning_rate=2e-4, fp16=True, logging_steps=2, eval_strategy="epoch", save_strategy="no",
                max_length=3072, assistant_only_loss=False, report_to="none")
lora = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, target_modules="all-linear", task_type="CAUSAL_LM")
tr = SFTTrainer(model=model, args=cfg, train_dataset=ds["train"], eval_dataset=ds["test"], peft_config=lora, processing_class=tok)
tr.train(); tr.save_model("autosre-lora")
print("saved adapter; next: merge_and_unload, convert to GGUF, ollama create")
