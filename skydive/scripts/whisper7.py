"""One offline Korean command. Input is mono s16le 16 kHz. Only fixed IDs leave this worker."""
import hashlib, json, os, re, sys, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PACK = ROOT / 'model'
REVISION = '536b0662742c02347bc0e980a01041f333bce120'
HASHES = {
    'config.json': 'b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828',
    'tokenizer.json': 'fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab',
    'vocabulary.txt': '34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913',
    'model.bin': '3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671',
}

def verify(pack):
    if pack.is_symlink() or {p.name for p in pack.iterdir()} != set(HASHES):
        raise ValueError('pack')
    for name, wanted in HASHES.items():
        item = pack / name
        if not item.is_file() or item.is_symlink():
            raise ValueError('file')
        with item.open('rb') as f:
            if hashlib.file_digest(f, 'sha256').hexdigest() != wanted:
                raise ValueError('checksum')

def interpret(text):
    if not text or not text.isprintable() or len(text) > 96:
        return 'none'
    key = unicodedata.normalize('NFKC', text).replace(' ', '').strip('.!?').lower()
    if re.search(r'멈춰|그만|정지|중지|중단|스톱|스탑|취소|잠깐|내가할게|기다려|stop', key):
        return 'stop'
    doc = json.loads((ROOT/'viewer6.json').read_bytes())
    for command in doc['commands']:
        if any(key == s.replace(' ', '') for s in command['aliases']):
            return command['id']
    return 'none'

def load_model(pack=PACK):
    verify(pack)
    os.environ.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')
    from faster_whisper import WhisperModel
    return WhisperModel(str(pack), device='cpu', compute_type='int8',
                        local_files_only=True, cpu_threads=4)

PROMPT='사진 뷰어 명령 예시. 다음 사진, 이전 사진, 다음, 이전, 확대, 축소, 크게, 작게, 화면 맞춤, 전체 보기, 원래 크기, 위로, 아래로, 맨 위로, 맨 아래로, 왼쪽, 오른쪽, 처음으로, 끝으로, 첫 사진, 마지막 사진, 멈춰, 취소, 중지, 정지, 스톱, 그만, 잠깐, 중단. 모르는 말은 그대로 적는다.'

def decode(model, pcm):
    import numpy as np
    if not 6400 <= len(pcm) <= 96000 or len(pcm) % 2:
        return 'none'
    samples = np.frombuffer(pcm, dtype='<i2').astype('float32')/32768.
    if np.abs(samples).max() < .015:
        return 'none'
    pieces, _ = model.transcribe(samples, language='ko', beam_size=1,
        condition_on_previous_text=False, temperature=0.0, max_new_tokens=18, initial_prompt=PROMPT)
    return interpret(''.join(p.text for p in pieces).strip())

def main():
    pcm = sys.stdin.buffer.read(96001)
    if not 6400 <= len(pcm) <= 96000 or len(pcm) % 2:
        return 'none'
    return decode(load_model(), pcm)

if __name__ == '__main__':
    try:
        print(main())
    except Exception:
        print('unavailable')
        raise SystemExit(2)
