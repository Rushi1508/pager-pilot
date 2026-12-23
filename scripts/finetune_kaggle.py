# v2 LoRA fine-tune for the AutoSRE diagnosis step. Kaggle notebook: GPU T4 x2, Internet On, dataset attached.
# Changes vs v1: loss ONLY on the answer tokens, 4B base (matches the agent), 8 epochs, prompt built with
# enable_thinking=False (matches Ollama reasoning=False at inference), held-out accuracy check at the end.
# Run CELL 1, then CELL 2, then CELL 3 (each as its own notebook cell).

# ---------------- CELL 1 ----------------
# !pip -q install -U transformers peft trl datasets bitsandbytes accelerate

# ---------------- CELL 2: train + held-out check ----------------
import os, json, glob, torch
from datasets import Dataset
from peft import LoraConfig
from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
from trl import SFTTrainer, SFTConfig

BASE = os.getenv("BASE", "Qwen/Qwen3-4B")
DATA = (glob.glob("/kaggle/input/**/finetune.jsonl", recursive=True) or ["finetune.jsonl"])[0]
print("data:", DATA)
tok = AutoTokenizer.from_pretrained(BASE)

def conv(line):
    m = json.loads(line)["messages"]
    prompt = tok.apply_chat_template(m[:-1], tokenize=False, add_generation_prompt=True, enable_thinking=False)
    return {"prompt": prompt, "completion": m[-1]["content"] + "<|im_end|>"}

rows = [conv(l) for l in open(DATA, encoding="utf-8") if l.strip()]
ds = Dataset.from_list(rows).train_test_split(test_size=0.15, seed=0)
print(len(ds["train"]), "train /", len(ds["test"]), "held-out")

model = AutoModelForCausalLM.from_pretrained(
    BASE, torch_dtype=torch.float16, device_map="auto",
    quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.float16, bnb_4bit_quant_type="nf4"))
cfg = SFTConfig(output_dir="autosre-lora", num_train_epochs=8, per_device_train_batch_size=1, gradient_accumulation_steps=4,
                learning_rate=2e-4, fp16=True, logging_steps=4, eval_strategy="epoch", save_strategy="no",
                max_length=3072, completion_only_loss=True, gradient_checkpointing=True, report_to="none")
lora = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, target_modules="all-linear", task_type="CAUSAL_LM")
tr = SFTTrainer(model=model, args=cfg, train_dataset=ds["train"], eval_dataset=ds["test"], peft_config=lora, processing_class=tok)
tr.train(); tr.save_model("autosre-lora")

# held-out action accuracy (greedy), the number that matters
ok = 0
tr.model.eval()
for r in ds["test"]:
    ids = tok(r["prompt"], return_tensors="pt").to(tr.model.device)
    with torch.no_grad(): out = tr.model.generate(**ids, max_new_tokens=120, do_sample=False)
    txt = tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True)
    try: ok += json.loads(txt)["action"] == json.loads(r["completion"].replace("<|im_end|>", ""))["action"]
    except Exception: pass
print(f"HELD-OUT ACTION ACCURACY: {ok}/{len(ds['test'])}")

# ---------------- CELL 3: merge + GGUF (run only if accuracy looks good) ----------------
# import torch, subprocess
# from transformers import AutoModelForCausalLM, AutoTokenizer
# from peft import PeftModel
# del model, tr; torch.cuda.empty_cache()
# m = AutoModelForCausalLM.from_pretrained(BASE, torch_dtype=torch.float16, device_map="cpu")
# m = PeftModel.from_pretrained(m, "autosre-lora").merge_and_unload()
# m.save_pretrained("merged"); AutoTokenizer.from_pretrained(BASE).save_pretrained("merged")
# !pip -q install gguf sentencepiece
# !git clone -q --depth 1 https://github.com/ggml-org/llama.cpp
# !python llama.cpp/convert_hf_to_gguf.py merged --outfile autosre-sre-f16.gguf --outtype f16
# !cd llama.cpp && cmake -B build -DGGML_CUDA=OFF -DLLAMA_CURL=OFF >/dev/null && cmake --build build --target llama-quantize -j 4 >/dev/null
# !llama.cpp/build/bin/llama-quantize autosre-sre-f16.gguf autosre-sre.gguf Q4_K_M
# !rm -rf merged autosre-sre-f16.gguf && ls -lh autosre-sre.gguf
