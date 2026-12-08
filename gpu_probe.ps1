$ErrorActionPreference='Continue'
$wd='C:\Users\Administrator\Desktop\自动悬赏'
$py=Join-Path $wd '.venv\Scripts\python.exe'
$out=Join-Path $wd 'runs\gpu-log.txt'
$err=Join-Path $wd 'runs\gpu-err.txt'
Remove-Item $out,$err -ErrorAction SilentlyContinue
$p = Start-Process -FilePath $py -ArgumentList '-u','test_gpu_ocr6.py' -WorkingDirectory $wd -NoNewWindow -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
Start-Sleep -Seconds 70
"=== STDOUT ==="
Get-Content $out -Encoding utf8 -ErrorAction SilentlyContinue | Out-String -Width 200
"=== STDERR 关键行 ==="
Get-Content $err -Encoding utf8 -ErrorAction SilentlyContinue | Select-String -Pattern 'provider|CUDA|cudnn|failed' | Select-Object -First 6 | Out-String -Width 200
"=== 显存占用 ==="
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv 2>&1 | Out-String
if (!$p.HasExited) { Stop-Process -Id $p.Id -Force }
