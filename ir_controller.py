import glob
import os
import re
import subprocess
import threading
from config import LIRC_RX_DEV, LIRCD_CONFIGS_DIR

LIRCD_CONF_D = '/etc/lirc/lircd.conf.d'

LIRCD_CONF_TEMPLATE = '''\
begin remote
  name  {remote_name}
  flags RAW_CODES
  eps   30
  aeps  100
  gap   100000
  begin raw_codes
{raw_code_blocks}
  end raw_codes
end remote
'''

RAW_CODE_BLOCK_TEMPLATE = '''\
    name {button_name}
    {codes}
'''


def _conf_path(remote_name):
    return os.path.join(LIRCD_CONFIGS_DIR, f'{remote_name}.lircd.conf')


def _sync_symlinks():
    """Keep /etc/lirc/lircd.conf.d/ in sync with our configs dir."""
    existing = {os.path.basename(p) for p in glob.glob(os.path.join(LIRCD_CONF_D, '*.lircd.conf'))}
    wanted = {os.path.basename(p) for p in glob.glob(os.path.join(LIRCD_CONFIGS_DIR, '*.lircd.conf'))}
    for name in wanted - existing:
        src = os.path.join(LIRCD_CONFIGS_DIR, name)
        dst = os.path.join(LIRCD_CONF_D, name)
        subprocess.run(['sudo', 'ln', '-sf', src, dst], check=False)
    for name in existing - wanted:
        dst = os.path.join(LIRCD_CONF_D, name)
        subprocess.run(['sudo', 'rm', '-f', dst], check=False)


def _reload_lircd():
    _sync_symlinks()
    subprocess.run(['sudo', 'systemctl', 'restart', 'lircd'], check=False)


def write_lircd_conf(remote_name, buttons):
    """buttons: list of dicts with 'name' and 'raw_codes' (list of ints)"""
    blocks = []
    for btn in buttons:
        codes_str = ' '.join(str(c) for c in btn['raw_codes'])
        blocks.append(RAW_CODE_BLOCK_TEMPLATE.format(
            button_name=btn['name'],
            codes=codes_str,
        ))
    content = LIRCD_CONF_TEMPLATE.format(
        remote_name=remote_name,
        raw_code_blocks=''.join(blocks),
    )
    path = _conf_path(remote_name)
    with open(path, 'w') as f:
        f.write(content)
    _reload_lircd()


def append_button_to_conf(remote_name, button_name, raw_codes):
    """Add or replace a single button entry in the existing .lircd.conf file."""
    path = _conf_path(remote_name)
    new_block = RAW_CODE_BLOCK_TEMPLATE.format(
        button_name=button_name,
        codes=' '.join(str(c) for c in raw_codes),
    )

    if not os.path.exists(path):
        write_lircd_conf(remote_name, [{'name': button_name, 'raw_codes': raw_codes}])
        return

    with open(path, 'r') as f:
        content = f.read()

    # Replace existing button block if present
    pattern = rf'(    name {re.escape(button_name)}\n    [^\n]+\n)'
    if re.search(pattern, content):
        content = re.sub(pattern, new_block.lstrip('\n'), content)
    else:
        # Insert before "  end raw_codes"
        content = content.replace('  end raw_codes', new_block + '  end raw_codes')

    with open(path, 'w') as f:
        f.write(content)
    _reload_lircd()


def delete_remote_conf(remote_name):
    path = _conf_path(remote_name)
    if os.path.exists(path):
        os.remove(path)
    _reload_lircd()


def parse_mode2_output(output):
    """Parse mode2 -m --raw output into a list of integer pulse/space durations.
    Returns odd-length list (ends with pulse) with trailing inter-frame gap removed."""
    lines = output.strip().splitlines()
    codes = []
    for line in lines:
        line = line.strip()
        parts = line.split()
        if len(parts) == 2 and parts[0] in ('pulse', 'space'):
            val = int(parts[1])
            if val < 16000000:
                codes.append(val)
        elif line.isdigit():
            val = int(line)
            if val < 16000000:
                codes.append(val)
    # Remove trailing inter-frame gap spaces (>= 10ms) to get odd-length list
    while len(codes) > 1 and len(codes) % 2 == 0 and codes[-1] >= 10000:
        codes.pop()
    return codes


def learn_button(callback, timeout=15):
    """
    Run mode2 to capture one IR signal.
    callback(event, data): called with events:
        ('waiting', None)
        ('captured', raw_codes_list)
        ('error', message)
    Runs in a background thread; returns the thread.
    """
    def _run():
        callback('waiting', None)
        try:
            proc = subprocess.Popen(
                ['mode2', '-m', '-d', LIRC_RX_DEV, '--raw'],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            output_lines = []
            try:
                # Read until we get a long gap (signal end) or timeout
                import select
                import time
                deadline = time.time() + timeout
                last_data = time.time()
                while time.time() < deadline:
                    r, _, _ = select.select([proc.stdout], [], [], 0.5)
                    if r:
                        line = proc.stdout.readline()
                        if not line:
                            break
                        output_lines.append(line)
                        last_data = time.time()
                        # A gap > 100ms after receiving data means signal is done
                        parts = line.strip().split()
                        if (len(parts) == 2 and parts[0] == 'space'
                                and int(parts[1]) > 100000
                                and len(output_lines) > 5):
                            break
                    elif output_lines:
                        # No new data for 0.5s and we have data → done
                        break
            finally:
                proc.terminate()
                proc.wait(timeout=2)

            raw_codes = parse_mode2_output(''.join(output_lines))
            if len(raw_codes) < 4:
                callback('error', '未捕获到有效信号，请重试')
            else:
                callback('captured', raw_codes)
        except Exception as e:
            callback('error', str(e))

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    return t


def send_ir(remote_name, button_name):
    result = subprocess.run(
        ['irsend', 'SEND_ONCE', remote_name, button_name],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or 'irsend failed')


def read_raw_codes_from_conf(remote_name, button_name):
    """Read back raw codes for a button from its .lircd.conf (for export)."""
    path = _conf_path(remote_name)
    if not os.path.exists(path):
        return []
    with open(path) as f:
        content = f.read()
    pattern = rf'name {re.escape(button_name)}\s+([\d\s]+?)(?=name |\s*end raw_codes)'
    m = re.search(pattern, content, re.DOTALL)
    if not m:
        return []
    return [int(x) for x in m.group(1).split()]
