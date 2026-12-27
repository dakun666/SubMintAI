"""Stage verified Windows x64 NVIDIA libraries for the desktop app."""
import ctypes
import os
import sys
from pathlib import Path

from download_archive import extract_verified

# PyPI Windows wheels pinned by SHA-256. Do not install or execute wheel code.
WHEELS = (
    ('fa/76/4c80fa138333cc975743fd0687a745fccb30d167f906f13c1c7f9a85e5ea/nvidia_cuda_runtime_cu12-12.6.77-py3-none-win_amd64.whl',
     '86c58044c824bf3c173c49a2dbc7a6c8b53cb4e4dca50068be0bf64e9dab3f7f', 891773,
     'cuda_runtime', ('cudart64_12.dll',)),
    ('84/f7/985e9bdbe3e0ac9298fcc8cfa51a392862a46a0ffaccbbd56939b62a9c83/nvidia_cublas_cu12-12.6.4.1-py3-none-win_amd64.whl',
     '9e4fa264f4d8a4eb0cdbd34beadc029f453b3bafae02401e999cf3d5a5af75f8', 434535301,
     'cublas', ('cublas64_12.dll', 'cublasLt64_12.dll')),
    ('3d/90/0bd6e586701b3a890fd38aa71c387dab4883d619d6e5ad912ccbd05bfd67/nvidia_cudnn_cu12-9.10.2.21-py3-none-win_amd64.whl',
     'c6288de7d63e6cf62988f0923f96dc339cea362decb1bf5b3141883392a7d65e', 692992268,
     'cudnn', ('cudnn64_9.dll', 'cudnn_adv64_9.dll', 'cudnn_cnn64_9.dll', 'cudnn_ops64_9.dll',
               'cudnn_graph64_9.dll', 'cudnn_heuristic64_9.dll', 'cudnn_engines_precompiled64_9.dll',
               'cudnn_engines_runtime_compiled64_9.dll')),
)


def download(folder):
    total = sum(item[2] for item in WHEELS)
    done = 0
    folder.mkdir()
    for url, expected, size, package, names in WHEELS:
        members = [f'nvidia/{package}/bin/{name}' for name in names]
        extract_verified(folder, 'https://files.pythonhosted.org/packages/' + url, expected, size, members, done, total)
        done += size


if __name__ == '__main__':
    target = Path(sys.argv[1]) / 'cuda-runtime'
    download(target)
    with os.add_dll_directory(str(target)):
        for library in ('cudart64_12.dll', 'cublasLt64_12.dll', 'cublas64_12.dll', 'cudnn64_9.dll'):
            ctypes.WinDLL(str(target / library))
