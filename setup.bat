@echo off
setlocal EnableExtensions
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

REM setup.bat - Chay MOT LAN DUY NHAT de cai dat moi truong cho may moi.
REM Moi file sinh ra (venv, model EasyOCR, YOLO, database, anh tam) deu nam trong cache\.
REM Sau khi chay xong, moi lan sau chi can chay: run.bat
cd /d "%~dp0"

echo ====================================================
echo  CAI DAT SMART PARKING (chi can chay 1 lan)
echo ====================================================
echo.

REM 1. Tim trinh thong dich Python 3 hop le (tranh stub Microsoft Store)
set "SYS_PY="
where py >nul 2>nul
if %ERRORLEVEL%==0 (
    py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 2)" >nul 2>nul
    if %ERRORLEVEL%==0 (
        set "SYS_PY=py -3"
    )
)
if not defined SYS_PY (
    where python >nul 2>nul
    if %ERRORLEVEL%==0 (
        python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 2)" >nul 2>nul
        if %ERRORLEVEL%==0 (
            set "SYS_PY=python"
        )
    )
)
if not defined SYS_PY (
    echo [LOI] Khong tim thay Python 3.10 tro len trong PATH.
    echo Hay cai Python tai https://www.python.org/downloads/
    echo va tich chon "Add Python to PATH" khi cai dat, roi chay lai setup.bat.
    pause
    exit /b 1
)

for /f "delims=" %%v in ('%SYS_PY% -c "import sys; print(sys.version.split()[0])"') do echo Da tim thay Python %%v (%SYS_PY%).
echo.

REM 2. Tao cac thu muc can thiet
for %%d in ("cache" "cache\tmp" "cache\easyocr_models" "cache\yolo" "static\in" "static\out") do (
    if not exist %%~d mkdir %%~d
)

REM 3. Tao virtual environment rieng trong cache\venv
set "VENV_PY=%~dp0cache\venv\Scripts\python.exe"
if not exist "%VENV_PY%" (
    if exist "cache\venv" (
        echo [LOI] Thu muc cache\venv bi hong ^(khong co Scripts\python.exe^).
        echo Hay xoa thu muc cache\venv roi chay lai setup.bat.
        pause
        exit /b 1
    )
    echo [1/5] Dang tao virtual environment trong cache\venv ...
    %SYS_PY% -m venv "cache\venv"
    if %ERRORLEVEL% NEQ 0 (
        echo [LOI] Khong tao duoc virtual environment trong cache\venv.
        pause
        exit /b 1
    )
) else (
    echo [1/5] Da co virtual environment trong cache\venv, bo qua buoc tao.
)

REM 4. Cai dat thu vien tu requirements.txt
echo.
echo [2/5] Dang cai thu vien tu requirements.txt ...
"%VENV_PY%" -m pip install --upgrade pip
if %ERRORLEVEL% NEQ 0 (
    echo [CANH BAO] Khong nang cap duoc pip, tiep tuc cai thu vien voi pip hien tai...
)
"%VENV_PY%" -m pip install -r requirements.txt
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo ====================================================
    echo  [LOI] Cai thu vien that bai. Xem thong bao loi o tren
    echo  (thuong do mat mang, thieu dung luong hoac phien ban
    echo  Python chua tuong thich voi torch/easyocr).
    echo ====================================================
    pause
    exit /b 1
)

REM Kiem tra nhanh cac goi cot loi
"%VENV_PY%" -c "import flask, lunar_vn, numpy, cv2, PIL, openpyxl, reportlab; print('Kiem tra import thu vien cot loi: OK')"
if %ERRORLEVEL% NEQ 0 (
    echo [LOI] Mot so thu vien cot loi chua import duoc. Hay chay lai setup.bat khi co mang.
    pause
    exit /b 1
)

REM 5. Tai model EasyOCR (can Internet lan dau)
echo.
echo [3/5] Dang tai san model EasyOCR (chi tai 1 lan, can Internet)...
"%VENV_PY%" -c "import sys; sys.path.insert(0, 'py'); import easyocr; from config import EASYOCR_DIR; easyocr.Reader(['en'], gpu=False, model_storage_directory=EASYOCR_DIR, user_network_directory=EASYOCR_DIR); print('Da tai xong model EasyOCR.')"
if %ERRORLEVEL% NEQ 0 (
    echo [CANH BAO] Khong tai duoc model EasyOCR.
    echo Ung dung van chay duoc de test giao dien/CSDL; nhan dien OCR can Internet de tai model.
)

REM 6. Tai model YOLOv8 nhan dien vung bien so (tuy chon)
echo.
echo [4/5] Dang tai model YOLOv8 nhan dien vung bien so (tuy chon, can Internet)...
"%VENV_PY%" "py\download_yolo_model.py"

REM 7. Khoi tao database va du lieu khoi dau + chatbot noi bo
echo.
echo [5/5] Dang khoi tao database (cache\parking.db) va chatbot noi bo...
"%VENV_PY%" -c "import sys; sys.path.insert(0, 'py'); import database; database.init_db(); print('Da khoi tao database (cache/parking.db).')"
if %ERRORLEVEL% NEQ 0 (
    echo [LOI] Khoi tao database that bai. Xem thong bao loi o tren.
    pause
    exit /b 1
)

echo.
echo ====================================================
echo  CAI DAT HOAN TAT!
echo.
echo  Chay ung dung:
echo      run.bat
echo      Mo trinh duyet: http://localhost:5000
echo.
echo  Chay kiem thu nhanh:
echo      cache\venv\Scripts\python.exe -m unittest discover -s tests
echo ====================================================
pause
