@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

cd /d "%~dp0"

set "PYTHON_CMD="
where python >nul 2>nul
if %errorlevel%==0 (
    set "PYTHON_CMD=python"
) else (
    where py >nul 2>nul
    if %errorlevel%==0 (
        set "PYTHON_CMD=py -3"
    )
)

if not defined PYTHON_CMD (
    echo [錯誤] 找不到 Python 3，請先安裝 Python 3.12 以上版本並加入 PATH。
    pause
    exit /b 1
)

if not exist "data\indiegala.db" (
    echo.
    echo [提示] 尚未找到本機資料庫：data\indiegala.db
    echo 首次使用需先執行 fetch_data.py 抓取 IndieGala 全站商品與即時匯率。
    echo.
    choice /C YN /M "是否立即執行 fetch_data.py 建立資料庫"
    if errorlevel 2 (
        echo.
        echo 已取消建庫。請之後手動執行：
        echo     %PYTHON_CMD% fetch_data.py
        echo.
        pause
        exit /b 1
    )
    echo.
    echo 正在執行 %PYTHON_CMD% fetch_data.py ...
    %PYTHON_CMD% fetch_data.py
    if errorlevel 1 (
        echo.
        echo [錯誤] 資料抓取或建庫失敗，請檢查上方錯誤訊息後重試。
        pause
        exit /b 1
    )
    if not exist "data\indiegala.db" (
        echo.
        echo [錯誤] 執行完成但仍找不到 data\indiegala.db，請檢查 fetch_data.py 輸出。
        pause
        exit /b 1
    )
)

echo.
echo 正在啟動 IndieGala 跨區比價伺服器...
%PYTHON_CMD% server.py %*
set "EXIT_CODE=%errorlevel%"
if not "%EXIT_CODE%"=="0" (
    echo.
    echo [提示] 伺服器異常結束（錯誤碼：%EXIT_CODE%）。
    pause
)
exit /b %EXIT_CODE%
