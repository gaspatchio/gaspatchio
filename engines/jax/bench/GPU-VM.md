# Running the state-graph benchmark on a GPU VM

What to do, command by command, to run `bench/state_graph_probe.py` on an Azure GPU VM
and bring the reports back. It is written to be followed by whoever holds an `az` login.

**Local** below means the machine holding the checkout and the `az` login. Every block
is run from Local unless it says otherwise; the VM is driven through `ssh`, so one
terminal is enough.

**One rule for the whole file: section 11 always runs.** A failed step, a benchmark that
went wrong or a session that died all end there. Nothing about a bad run is a reason to
keep the VM, and a result that was not copied back is the one thing worth a retry first.

Nothing account-specific belongs in this file or in a commit: no subscription id, no
address, no email. `RUN_DIR` is outside the checkout and is never committed.

## 1. The variables

Save this as `~/gpu-vm-run/vars.sh`, with the first group filled in. Every block below
starts by reading it, so a shell that keeps no state between commands still works.

```sh
# The four things this run provisions.
SUBSCRIPTION="<subscription name or id>"
LOCATION="uksouth"
RESOURCE_GROUP="rg-gaspatchio-gpu-bench-<YYYYMMDD>"
VM_NAME="gspio-gpu-bench"
VM_SIZE="Standard_NC24ads_A100_v4"
QUOTA_FAMILY="StandardNCADSA100v4Family"
VM_VCPUS=24

# Local paths and the branch to run.
REPO="<absolute path of the local checkout>"
BRANCH="<the branch to run>"
RUN_DIR="$HOME/gpu-vm-run"
SSH_KEY="$RUN_DIR/vm_key"

VM_USER="azureuser"
PURPOSE_TAG="gaspatchio-gpu-bench"
SHUTDOWN_AFTER_HOURS=12

vm() {
  ssh -i "$SSH_KEY" -o StrictHostKeyChecking=accept-new \
    -o UserKnownHostsFile="$RUN_DIR/known_hosts" "$VM_USER@${VM_IP}" "$@"
}
vm_copy() {
  scp -r -i "$SSH_KEY" -o StrictHostKeyChecking=accept-new \
    -o UserKnownHostsFile="$RUN_DIR/known_hosts" "$@"
}
```

Write `${VM_IP}` with its braces wherever it is followed by a colon: in zsh, `$VM_IP:t`
is a modifier on the variable and silently eats the path.

**The size.** The default is the A100, which is what a float64 performance figure needs.

| | `VM_SIZE` | `QUOTA_FAMILY` | `VM_VCPUS` | What it can claim |
|---|---|---|---|---|
| Default | `Standard_NC24ads_A100_v4` | `StandardNCADSA100v4Family` | 24 | Correctness and performance |
| Alternative | `Standard_NC4as_T4_v3` | `Standard NCASv3_T4 Family` | 4 | **Correctness only** |

A T4 runs float64 at about 1/32 of its float32 rate, so its timings say nothing about a
larger card and may lose to a laptop's CPU. A full-grid book at bucket 1200 cannot fit
its 16 GB.

## 2. Check the quota first

This comes before anything is created, and it stops the run if the family has too few
free vCPUs. A family with no row at all counts as too few.

```sh
( . "$HOME/gpu-vm-run/vars.sh"
  row=$(az vm list-usage --subscription "$SUBSCRIPTION" --location "$LOCATION" \
    --query "[?name.value=='$QUOTA_FAMILY'] | [0].[currentValue, limit]" -o tsv)
  [ -n "$row" ] || { echo "STOP: no quota row named '$QUOTA_FAMILY' in $LOCATION; nothing exists yet, so section 11 is not needed"; exit 1; }
  used=$(printf '%s' "$row" | cut -f1)
  limit=$(printf '%s' "$row" | cut -f2)
  free=$((limit - used))
  echo "$QUOTA_FAMILY in $LOCATION: used $used, limit $limit, free $free, needs $VM_VCPUS"
  [ "$free" -ge "$VM_VCPUS" ] || { echo "STOP: request more quota, or use the alternative size; nothing exists yet, so section 11 is not needed"; exit 1; }
)
```

If it stops, nothing exists yet and there is nothing to tear down.

Then confirm the size can be placed in the region. The restriction list must come back
empty; a `NotAvailableForSubscription` or a zone restriction means choosing another
region.

```sh
. "$HOME/gpu-vm-run/vars.sh"
az vm list-skus --subscription "$SUBSCRIPTION" --location "$LOCATION" --size "$VM_SIZE" \
  --all --query "[].restrictions" -o json
```

## 3. Get everything ready on Local

**What exists now.** These two listings are what section 11 compares against.

```sh
. "$HOME/gpu-vm-run/vars.sh"
mkdir -p "$RUN_DIR/results"
az group list --subscription "$SUBSCRIPTION" --query "[].name" -o tsv | sort > "$RUN_DIR/groups-before.txt"
az resource list --subscription "$SUBSCRIPTION" --query "[].id" -o tsv | sort > "$RUN_DIR/resources-before.txt"
```

**The SSH key**, generated for this run and deleted with it.

```sh
. "$HOME/gpu-vm-run/vars.sh"
ssh-keygen -q -t ed25519 -N '' -C gpu-vm-run -f "$SSH_KEY"
```

**The core wheel.** It must be the manylinux wheel built from this branch's commit, with
the same extension the CPU figures were measured on. Build it from `bindings/python`
with `.venv/bin/maturin build --release --interpreter .venv/bin/python --out "$RUN_DIR/wheel"`
if there is none left from the branch's last build, then check its digest:

```sh
( . "$HOME/gpu-vm-run/vars.sh"
  WHEEL=$(ls -1 "$RUN_DIR"/wheel/gaspatchio-*.whl)
  EXPECTED=$(sha256sum "$REPO"/engines/jax/.venv/lib/python3.13/site-packages/gaspatchio/_internal*.so | cut -c1-16)
  IN_WHEEL=$("$REPO"/engines/jax/.venv/bin/python - "$WHEEL" <<'PY'
import fnmatch, hashlib, sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as wheel:
    name = next(n for n in wheel.namelist() if fnmatch.fnmatch(n, "gaspatchio/_internal*.so"))
    print(hashlib.sha256(wheel.read(name)).hexdigest()[:16])
PY
  )
  echo "engine venv $EXPECTED, wheel $IN_WHEEL"
  [ "$EXPECTED" = "$IN_WHEEL" ] || { echo "STOP: this wheel is not the build the CPU figures were measured on; nothing exists yet, so section 11 is not needed"; exit 1; }
)
```

**The dependency lists.** They are exported here, on Local, by whoever holds the
checkout, and copied across; the VM has no `uv` and needs none. `--locked` keeps the
export from touching the lock. The core is left out because it arrives as the wheel, and
the project line because the engine is installed from its own directory in section 7.

```sh
. "$HOME/gpu-vm-run/vars.sh"
( cd "$REPO/engines/jax" && uv export --locked --no-emit-package gaspatchio --no-emit-project -o "$RUN_DIR/engine-requirements.txt" )
( cd "$REPO/bindings/python" && uv export --locked --no-emit-package gaspatchio --no-emit-project -o "$RUN_DIR/core-requirements.txt" )
```

**The branch, at its commit.** A bundle needs no GitHub credentials on the VM, and it
does not carry Git LFS objects, so the LFS-held files go across in a tar of their own.
Without them the model books are pointer files and the suite cannot read them.

```sh
( . "$HOME/gpu-vm-run/vars.sh"
  cd "$REPO" || exit 1
  [ -z "$(git status --porcelain)" ] || { echo "STOP: commit or set aside local changes first; nothing exists yet, so section 11 is not needed"; exit 1; }
  git bundle create "$RUN_DIR/checkout.bundle" "$BRANCH"
  git bundle verify "$RUN_DIR/checkout.bundle"
  git lfs ls-files -n > "$RUN_DIR/lfs-files.txt"
  tar -czf "$RUN_DIR/lfs-files.tgz" -T "$RUN_DIR/lfs-files.txt"
  EXPECTED=$(sha256sum engines/jax/.venv/lib/python3.13/site-packages/gaspatchio/_internal*.so | cut -c1-16)
  printf 'BRANCH=%s\nCOMMIT=%s\nEXPECTED_DIGEST=%s\n' "$BRANCH" "$(git rev-parse "$BRANCH")" "$EXPECTED" > "$RUN_DIR/run.env"
  cat "$RUN_DIR/run.env"
)
```

## 4. Provision the VM

**One new resource group, used only for this run.** `az group create` succeeds quietly
on a group that already exists, and section 11 deletes this group by name, so the name
has to be proved new first.

```sh
( . "$HOME/gpu-vm-run/vars.sh"
  [ "$(az group exists --subscription "$SUBSCRIPTION" --name "$RESOURCE_GROUP")" = "false" ] \
    || { echo "STOP: $RESOURCE_GROUP already exists and is not this run's; choose another name, and do not run section 11 on it"; exit 1; }
  az group create --subscription "$SUBSCRIPTION" --name "$RESOURCE_GROUP" \
    --location "$LOCATION" --tags "purpose=$PURPOSE_TAG" -o table
)
```

**The VM.** Ubuntu 22.04 (Gen 2, glibc 2.35), because the wheel is `manylinux_2_34` and
22.04 is the release Azure's driver extension lists for CUDA. Secure Boot is off, since
the extension does not support it; if the subscription refuses `Standard`, use
`--security-type TrustedLaunch --enable-secure-boot false --enable-vtpm false`. SSH is
key-only, and no inbound rule exists yet.

```sh
. "$HOME/gpu-vm-run/vars.sh"
ip=$(az vm create --subscription "$SUBSCRIPTION" --resource-group "$RESOURCE_GROUP" \
  --name "$VM_NAME" --size "$VM_SIZE" \
  --image Canonical:0001-com-ubuntu-server-jammy:22_04-lts-gen2:latest \
  --security-type Standard --os-disk-size-gb 128 \
  --admin-username "$VM_USER" --authentication-type ssh --ssh-key-values "$SSH_KEY.pub" \
  --public-ip-sku Standard --nsg "$VM_NAME-nsg" --nsg-rule NONE \
  --query publicIpAddress -o tsv)
[ -n "$ip" ] && printf 'VM_IP="%s"\n' "$ip" >> "$HOME/gpu-vm-run/vars.sh"
echo "VM at $ip"
```

If the subscription refuses `--security-type Standard`, re-run this block with the
fallback above first. On any other failure, or if the fallback fails too, go to section
11: the group exists and may hold a part-built VM.

**Auto-shutdown**, straight away, as the backstop for a dead session. It stops compute
billing and **does not stop the disk**, which, with the public IP, bills until the group
is deleted. It is not the teardown. The time is UTC.

```sh
( . "$HOME/gpu-vm-run/vars.sh"
  az vm auto-shutdown --subscription "$SUBSCRIPTION" --resource-group "$RESOURCE_GROUP" \
    --name "$VM_NAME" --time "$(date -u -d "+$SHUTDOWN_AFTER_HOURS hours" +%H%M)" \
    || { echo "STOP: auto-shutdown was not set; go to section 11"; exit 1; }
  status=$(az resource show --subscription "$SUBSCRIPTION" --resource-group "$RESOURCE_GROUP" \
    --resource-type Microsoft.DevTestLab/schedules --name "shutdown-computevm-$VM_NAME" \
    --query properties.status -o tsv)
  [ "$status" = "Enabled" ] || { echo "STOP: no enabled shutdown schedule on $VM_NAME; go to section 11"; exit 1; }
  echo "auto-shutdown schedule: $status"
)
```

Do not go on without that last line: a VM with no backstop is torn down, not run.

**SSH, open only to this machine's own address.**

```sh
. "$HOME/gpu-vm-run/vars.sh"
CALLER_IP=$(curl -4 -fsS https://ifconfig.me)
az network nsg rule create --subscription "$SUBSCRIPTION" --resource-group "$RESOURCE_GROUP" \
  --nsg-name "$VM_NAME-nsg" --name ssh-from-caller --priority 1000 \
  --direction Inbound --access Allow --protocol Tcp \
  --source-address-prefixes "$CALLER_IP/32" --destination-port-ranges 22 -o table
vm 'uname -a; ldd --version | head -1'
```

The glibc line must read 2.34 or later.

## 5. The NVIDIA driver

Azure's extension installs the CUDA driver and may reboot the VM. It holds the `apt`
lock while it runs, so it comes before section 6.

```sh
. "$HOME/gpu-vm-run/vars.sh"
az vm extension set --subscription "$SUBSCRIPTION" --resource-group "$RESOURCE_GROUP" \
  --vm-name "$VM_NAME" --name NvidiaGpuDriverLinux --publisher Microsoft.HpcCompute
az vm extension list --subscription "$SUBSCRIPTION" --resource-group "$RESOURCE_GROUP" \
  --vm-name "$VM_NAME" -o table
vm 'nvidia-smi'
```

`nvidia-smi` must show the card; retry once SSH is back if the VM rebooted. If the
extension fails (its log is `/var/log/azure/nvidia-vmext-status` on the VM), install
Ubuntu's driver instead, then reboot and run `nvidia-smi` again:

```sh
. "$HOME/gpu-vm-run/vars.sh"
vm 'sudo apt-get update && sudo apt-get install -y ubuntu-drivers-common && sudo ubuntu-drivers install --gpgpu && sudo reboot'
```

## 6. Copy across and check out

```sh
. "$HOME/gpu-vm-run/vars.sh"
vm 'mkdir -p ~/transfer ~/results ~/work'
vm_copy "$RUN_DIR/checkout.bundle" "$RUN_DIR/lfs-files.tgz" "$RUN_DIR/run.env" \
  "$RUN_DIR/engine-requirements.txt" "$RUN_DIR/core-requirements.txt" \
  "$RUN_DIR"/wheel/gaspatchio-*.whl "$VM_USER@${VM_IP}:transfer/"
```

The operating-system packages. Ubuntu 22.04 ships no Python 3.13, so it comes from the
`deadsnakes` PPA.

```sh
. "$HOME/gpu-vm-run/vars.sh"
vm 'bash -s' <<'REMOTE'
set -euo pipefail
trap 'echo "STOP: this step failed on the VM; fix it and re-run, or go to section 11"' ERR
sudo apt-get update
sudo apt-get install -y software-properties-common
sudo add-apt-repository -y ppa:deadsnakes/ppa
sudo apt-get update
sudo apt-get install -y git git-lfs tmux python3.13 python3.13-venv
python3.13 --version
REMOTE
```

The checkout. Cloning with smudge skipped leaves LFS pointers, the tar replaces them with
the real files, and `git add -u` refreshes the index so the probe's `dirty` flag reads
false: git does not re-hash a tracked file whose size differs from the index, so without
it every LFS file reads as modified.

```sh
. "$HOME/gpu-vm-run/vars.sh"
vm 'bash -s' <<'REMOTE'
set -euo pipefail
trap 'echo "STOP: this step failed on the VM; fix it and re-run, or go to section 11"' ERR
. ~/transfer/run.env
GIT_LFS_SKIP_SMUDGE=1 git clone --quiet --branch "$BRANCH" ~/transfer/checkout.bundle ~/checkout
cd ~/checkout
git lfs install --local --skip-smudge
tar -xzf ~/transfer/lfs-files.tgz
git add -u
[ -z "$(git status --porcelain)" ] || { echo "STOP: the checkout is dirty; fix it, or go to section 11"; exit 1; }
[ "$(git rev-parse HEAD)" = "$COMMIT" ] || { echo "STOP: wrong commit; fix it, or go to section 11"; exit 1; }
echo "checkout at $(git rev-parse --short HEAD)"
REMOTE
```

## 7. Two venvs from one wheel

This is the VM's own install path. The rule against `pip` on Local does not reach it.
Both venvs get the same wheel: `engines/jax/.venv` runs the engine and
`bindings/python/.venv` runs the Polars reference. The CUDA install is held to the `jax`
the lock resolved, so the CPU and GPU figures are one `jax`; a bare `--upgrade` would
move it.

```sh
. "$HOME/gpu-vm-run/vars.sh"
vm 'bash -s' <<'REMOTE'
set -euo pipefail
trap 'echo "STOP: this step failed on the VM; fix it and re-run, or go to section 11"' ERR
. ~/transfer/run.env
WHEEL=$(ls -1 ~/transfer/gaspatchio-*.whl)

cd ~/checkout/engines/jax
python3.13 -m venv .venv
.venv/bin/python -m pip install --no-deps "$WHEEL"
.venv/bin/python -m pip install --no-deps -r ~/transfer/engine-requirements.txt
.venv/bin/python -m pip install -e . --no-deps
JAX=$(.venv/bin/python -c "from importlib.metadata import version; print(version('jax'))")
.venv/bin/python -m pip install --upgrade "jax[cuda12]==$JAX"

cd ~/checkout/bindings/python
python3.13 -m venv .venv
.venv/bin/python -m pip install --no-deps "$WHEEL"
.venv/bin/python -m pip install --no-deps -r ~/transfer/core-requirements.txt

for venv in ~/checkout/engines/jax/.venv ~/checkout/bindings/python/.venv; do
  digest=$(sha256sum "$venv"/lib/python3.13/site-packages/gaspatchio/_internal*.so | cut -c1-16)
  echo "$venv extension $digest"
  [ "$digest" = "$EXPECTED_DIGEST" ] || { echo "STOP: not the build the CPU figures were measured on; repeat section 7, or go to section 11"; exit 1; }
done
REMOTE
```

## 8. Check the device and set the environment

```sh
. "$HOME/gpu-vm-run/vars.sh"
vm 'bash -s' <<'REMOTE'
set -euo pipefail
trap 'echo "STOP: this step failed on the VM; fix it and re-run, or go to section 11"' ERR
cat > ~/gpu-env.sh <<'ENV'
export XLA_FLAGS=--xla_gpu_deterministic_ops=true
export XLA_PYTHON_CLIENT_PREALLOCATE=false
export JAX_COMPILATION_CACHE_DIR=$HOME/work/jax-cache
ENV
. ~/gpu-env.sh
mkdir -p "$JAX_COMPILATION_CACHE_DIR"
cd ~/checkout/engines/jax
.venv/bin/python -c "import jax; print(jax.__version__, jax.default_backend(), jax.devices())"
{
  date -u; uname -a; head -4 /etc/os-release
  nvidia-smi
  nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
  .venv/bin/python -m pip list 2>/dev/null | grep -iE '^(jax|jaxlib|polars|gaspatchio|nvidia-|cuda)'
  git -C ~/checkout rev-parse HEAD
} > ~/results/vm.txt
cat ~/results/vm.txt
REMOTE
```

The first line must say `gpu` and name the card. `cpu` means the CUDA install did not
take, and nothing after this step would measure a GPU: fix it before going on. `vm.txt`
is the record of the card, the driver, the CUDA version `nvidia-smi` reports and the
`jax` that ran.

## 9. Run, in order

Each step runs under `tmux` so a dropped SSH session cannot kill it. Start one, wait for
it, and read it before starting the next. A session has finished when this prints
`finished`, and the last line of its log is the exit status:

```sh
. "$HOME/gpu-vm-run/vars.sh"
vm 'tmux has-session -t bench 2>/dev/null && echo running || echo finished; tail -3 ~/results/*.log'
```

**The engine suite, report only.** Its CPU ratchets are records of one CPU, and values on
a card are expected to move inside the agreement band.

```sh
. "$HOME/gpu-vm-run/vars.sh"
vm "tmux new-session -d -s bench '. ~/gpu-env.sh; cd ~/checkout/engines/jax; .venv/bin/python -m pytest -q -rfE > ~/results/engine-suite.log 2>&1; echo \"exit status \$?\" >> ~/results/engine-suite.log'"
```

Record the counts and every failure. A failure saying `No module named
'gaspatchio._internal'` means the install is broken, whichever test it came from: stop
there, because nothing after it would measure this wheel. Repeat section 7 if that can
mend it; otherwise go to section 11.

**The state-graph tests, held to the agreement band**, 1e-12 of a line's scale.

```sh
. "$HOME/gpu-vm-run/vars.sh"
vm "tmux new-session -d -s bench '. ~/gpu-env.sh; cd ~/checkout/engines/jax; .venv/bin/python -m pytest -q -s -rfE tests/test_state_graph.py tests/test_state_graph_doors.py > ~/results/state-graph-tests.log 2>&1; echo \"exit status \$?\" >> ~/results/state-graph-tests.log'"
```

Read it as follows. `test_state_graph_doors.py` must pass whole. In `test_state_graph.py`
the printed `worst ratio` of every model must be below 1e-12, and a failure at `assert
worst < BAND` or at the verdict stops the run's claim. A failure at the two lines after
those, `at.node_id == recorded["node"]` and `worst <= recorded["ratio"]`, is the CPU
ratchet and is recorded, not held against the card. `ip-reserve-full` skips here, its
bit-for-bit claim being the CPU's; the next step holds it to the band.

**The agreement, run twice and compared bitwise.** This writes the check and runs it.
Each committed state-graph model takes a fresh Polars reference and two runs on the
card. It requires the device to be a GPU with float64 on, every value-bearing node to
agree within the band, the two runs to be identical to the bit, and no cell to be -0.0
where Polars holds +0.0. A negative zero is the case to watch: the fold's opaque zero and
its unguarded body have never run on a GPU.

```sh
. "$HOME/gpu-vm-run/vars.sh"
vm 'bash -s' <<'REMOTE'
set -euo pipefail
trap 'echo "STOP: this step failed on the VM; fix it and re-run, or go to section 11"' ERR
cat > ~/work/agreement_twice.py <<'PY'
"""Run each state-graph model twice on this device and hold it to the band."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import jax
import polars as pl

import gaspatchio_jax  # turns x64 on
from bench.state_graph_probe import BAND, CORE, _negative_zeros
from gaspatchio.engines import engine_named
from gaspatchio.engines.compare import compare_results
from gaspatchio.engines.protocol import VALUE_BEARING, FrameSink, read_manifest
from tests.models.export import STATE_GRAPH_FOLDER, STATE_GRAPHS


def differing_bits(first, second):
    """Name the columns of two runs that are not the same bit for bit."""
    differing = sorted(set(first.columns) ^ set(second.columns))
    for name in sorted(set(first.columns) & set(second.columns)):
        left, right = first[name], second[name]
        if left.dtype.is_nested():
            left, right = left.explode(), right.explode()
        same = left.is_null().equals(right.is_null()) and (
            left.to_numpy().tobytes() == right.to_numpy().tobytes()
            if left.dtype.is_float()
            else left.equals(right)
        )
        if not same:
            differing.append(name)
    return differing


def qualified(model, source, scratch):
    """Return one model's fresh reference, its two runs and the verdict on them."""
    artifact = json.loads(
        (STATE_GRAPH_FOLDER / f"{model}.artifact.json").read_text(encoding="utf-8")
    )
    book = STATE_GRAPH_FOLDER / "book.parquet"
    reference = scratch / f"{model}.parquet"
    done = subprocess.run(
        [
            str(CORE / ".venv/bin/gspio"),
            "run",
            "--every-node",
            str(STATE_GRAPH_FOLDER / source),
            str(book),
            "-o",
            str(reference),
        ],
        capture_output=True,
        text=True,
        check=False,
        cwd=CORE / ".venv",
    )
    if done.returncode != 0:
        raise RuntimeError(done.stdout + done.stderr)
    frame, polars = pl.read_parquet(book), pl.read_parquet(reference)
    engine = engine_named("jax")
    first = engine.run(artifact, frame, FrameSink(), every_node=True)
    second = engine.run(artifact, frame, FrameSink(), every_node=True)
    report = compare_results(
        artifact,
        polars,
        first.columns,
        before_manifest=read_manifest(reference),
        after_manifest=first.manifest,
    )
    measured = [line for line in report.lines if line.max_ratio is not None]
    at = max(measured, key=lambda line: line.max_ratio or 0.0, default=None)
    worst = 0.0 if at is None else (at.max_ratio or 0.0)
    expected = {
        str(node["id"])
        for node in artifact["nodes"]
        if node.get("kind") in VALUE_BEARING
    }
    differing = differing_bits(first.columns, second.columns)
    zeros = _negative_zeros(polars, first.columns)
    checks = {
        "every_value_bearing_node_answered": set(first.manifest.columns) == expected,
        "nothing_missing": report.missing == (),
        "same_inputs": bool(report.same_inputs),
        "verdict_agree": report.verdict == "agree",
        "worst_inside_band": worst < BAND,
        "two_runs_bit_identical": differing == [],
        "no_negative_zero_where_polars_is_positive": not zeros,
    }
    return {
        "model": model,
        "worst_ratio": worst,
        "worst_node": None if at is None else at.node_id,
        "disagreeing": [l.node_id for l in report.lines if l.verdict != "agree"],
        "bit_differing_columns": differing,
        "negative_zeros_by_column": zeros,
        "checks": checks,
        "passed": all(checks.values()),
    }


def main():
    """Qualify every model and return the process exit status."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--allow-cpu", action="store_true", help="a dry run, never a gate")
    args = parser.parse_args()
    on_gpu = jax.default_backend() == "gpu"
    x64 = bool(jax.config.read("jax_enable_x64"))
    with tempfile.TemporaryDirectory() as scratch:
        models = [
            qualified(model, source, Path(scratch))
            for model, source in STATE_GRAPHS.items()
        ]
    passed = (on_gpu or args.allow_cpu) and x64 and all(m["passed"] for m in models)
    summary = {
        "backend": jax.default_backend(),
        "devices": [str(one) for one in jax.devices()],
        "x64": x64,
        "band": BAND,
        "models": models,
        "passed": passed,
    }
    text = json.dumps(summary, indent=2)
    args.report.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if passed else 1


sys.exit(main())
PY
tmux new-session -d -s bench '. ~/gpu-env.sh; cd ~/checkout/engines/jax; PYTHONPATH=$PWD .venv/bin/python ~/work/agreement_twice.py --report ~/results/agreement-twice.json > ~/results/agreement-twice.log 2>&1; echo "exit status $?" >> ~/results/agreement-twice.log'
REMOTE
```

Exit status 0 is the pass. On any other, `agreement-twice.json` names the model and the
check that failed. `XLA_FLAGS` from section 8 is what makes two runs comparable at all.

**The benchmark**, the same matrix as the CPU run, which took about a quarter of an hour
on a 4-vCPU machine.

```sh
. "$HOME/gpu-vm-run/vars.sh"
vm "tmux new-session -d -s bench '. ~/gpu-env.sh; cd ~/checkout/engines/jax; .venv/bin/python -m bench.state_graph_probe --report ~/results --name state-graph-gpu --work-dir ~/work/probe > ~/results/probe.log 2>&1; echo \"exit status \$?\" >> ~/results/probe.log'"
```

On the T4, add `--rows simple:24:1000,rated:60:1000,simple:full:1000`: the 1,000-policy
rows are the ones that carry the agreement, and correctness is all a T4 can show. The
report is rewritten after every row, so a run killed part way keeps what it finished.
A row that ran out of memory is a row saying so.

**Read the agreement and the negative zeros out of the benchmark's report.** Every row
that took the agreement must say `agree`, sit inside the band and show 0 negative zeros.

```sh
. "$HOME/gpu-vm-run/vars.sh"
vm 'python3 - ~/results/*state-graph-gpu.json' <<'PY'
import json
import sys

report = json.load(open(sys.argv[1], encoding="utf-8"))
bad = False
for row in report["rows"]:
    agreement = row.get("agreement")
    print(row["key"], row["outcome"], "" if agreement is None else {
        name: agreement.get(name)
        for name in ("verdict", "worst_ratio", "negative_zeros", "negative_zeros_by_column")
    })
    if agreement is not None and (
        agreement.get("verdict") != "agree"
        or agreement.get("worst_ratio", 1.0) >= 1e-12
        or agreement.get("negative_zeros") != 0
    ):
        bad = True
print("STOP: an agreement row failed; record it, then sections 10 and 11" if bad else "every agreement row holds")
sys.exit(1 if bad else 0)
PY
```

A failing row is a finding to report and does not change what happens next.

## 10. Copy the reports back

Do this whether or not the runs passed. The copy has to be on Local and checked before
anything is deleted.

```sh
. "$HOME/gpu-vm-run/vars.sh"
vm_copy "$VM_USER@${VM_IP}:results" "$RUN_DIR/"
ls -la "$RUN_DIR/results"
find "$RUN_DIR/results" -name '*state-graph-gpu.json' -size +0 | grep -q . && echo "the JSON report is here" || echo "NO JSON report"
find "$RUN_DIR/results" -name '*state-graph-gpu.md' -size +0 | grep -q . && echo "the Markdown report is here" || echo "NO Markdown report"
for name in vm.txt engine-suite.log state-graph-tests.log agreement-twice.json probe.log; do
  [ -s "$RUN_DIR/results/$name" ] && echo "present: $name" || echo "MISSING: $name"
done
```

A missing report is worth one more copy while the VM is up. If a run never produced it,
say so in the record and go on: a run that did not finish is still torn down. The
Markdown and JSON reports then go to `ref/32-benchmarks/results/` in the checkout.

## 11. Tear down

**Run this whether or not the benchmark succeeded, and whether or not section 10 found
everything.** Delete only the group this run created, by its exact name; never loop over
a listing. The tag check refuses a group that this run did not make.

First look, and delete nothing yet:

```sh
( . "$HOME/gpu-vm-run/vars.sh"
  : "${SUBSCRIPTION:?}" "${RESOURCE_GROUP:?}" "${PURPOSE_TAG:?}"
  tag=$(az group show --subscription "$SUBSCRIPTION" --name "$RESOURCE_GROUP" --query "tags.purpose" -o tsv)
  [ -n "$tag" ] && [ "$tag" = "$PURPOSE_TAG" ] || { echo "STOP in section 11: $RESOURCE_GROUP is missing or not tagged as this run's; delete nothing"; exit 1; }
  az resource list --subscription "$SUBSCRIPTION" --resource-group "$RESOURCE_GROUP" --query "[].[type, name]" -o tsv
)
```

The listing must be this run's VM, its disk, NIC, NSG, public IP, virtual network, driver
extension and shutdown schedule, or a part of that set if provisioning stopped early. If
anything else is in it, stop and delete nothing: this is not the group this run made.

Only then delete it. The delete blocks until it is done, which can take ten minutes or
more.

```sh
( . "$HOME/gpu-vm-run/vars.sh"
  : "${SUBSCRIPTION:?}" "${RESOURCE_GROUP:?}" "${PURPOSE_TAG:?}"
  tag=$(az group show --subscription "$SUBSCRIPTION" --name "$RESOURCE_GROUP" --query "tags.purpose" -o tsv)
  [ -n "$tag" ] && [ "$tag" = "$PURPOSE_TAG" ] || { echo "STOP in section 11: $RESOURCE_GROUP is missing or not tagged as this run's; delete nothing"; exit 1; }
  az group delete --subscription "$SUBSCRIPTION" --name "$RESOURCE_GROUP" --yes
)
```

**Confirm it is gone.** This must print `false`:

```sh
. "$HOME/gpu-vm-run/vars.sh"
az group exists --subscription "$SUBSCRIPTION" --name "$RESOURCE_GROUP"
```

If it prints `true`, run `az group delete` again and wait; do not leave it.

**Confirm nothing else in the subscription was touched.** Compare against the listings
from section 3. Both diffs must be empty, or every line must be accounted for by someone
else's work in the subscription.

```sh
. "$HOME/gpu-vm-run/vars.sh"
az group list --subscription "$SUBSCRIPTION" --query "[].name" -o tsv | sort | diff "$RUN_DIR/groups-before.txt" -
az resource list --subscription "$SUBSCRIPTION" --query "[].id" -o tsv | sort | diff "$RUN_DIR/resources-before.txt" -
```

One line is expected and harmless if the subscription had no network watcher in this
region: Azure creates a `NetworkWatcherRG` group and a watcher on its own when a virtual
network first appears there. Leave it alone and note it.

**Then remove the run's key**, since the VM it opened no longer exists:

```sh
. "$HOME/gpu-vm-run/vars.sh"
rm -f "$SSH_KEY" "$SSH_KEY.pub" "$RUN_DIR/known_hosts"
```

**Optionally, sign out of Azure** when nothing else on this machine needs the login:

```sh
az logout
```
