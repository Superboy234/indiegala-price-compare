@echo off
chcp 65001 >nul
setlocal

cd /d "%~dp0"

set "PYTHON_CMD="
where python >nul 2>nul
if not errorlevel 1 goto :check_python
goto :try_py

:check_python
python --version >nul 2>nul
if not errorlevel 1 goto :use_python
goto :try_py

:use_python
set "PYTHON_CMD=python"
goto :check_db

:try_py
where py >nul 2>nul
if not errorlevel 1 goto :check_py
goto :no_python

:check_py
py -3 --version >nul 2>nul
if not errorlevel 1 goto :use_py
goto :no_python

:use_py
set "PYTHON_CMD=py -3"
goto :check_db

:no_python
echo [錯誤] 找不到 Python 3，請先安裝 Python 3.12 以上版本並加入 PATH。
pause
exit /b 1

:check_db
if exist "data\indiegala.db" goto :start_server

echo.
echo [提示] 尚未找到本機資料庫：data\indiegala.db
echo 首次使用需先執行 fetch_data.py 抓取 IndieGala 全站商品與即時匯率。
echo.
choice /C YN /M "是否立即執行 fetch_data.py 建立資料庫"
if errorlevel 2 goto :cancel_fetch

echo.
echo 正在執行 %PYTHON_CMD% fetch_data.py ...
%PYTHON_CMD% fetch_data.py
if errorlevel 1 goto :fetch_failed
if not exist "data\indiegala.db" goto :db_still_missing
goto :start_server

:cancel_fetch
echo.
echo 已取消建庫。請之後手動執行：
echo     %PYTHON_CMD% fetch_data.py
echo.
pause
exit /b 1

:fetch_failed
echo.
echo [錯誤] 資料抓取或建庫失敗，請檢查上方錯誤訊息後重試。
pause
exit /b 1

:db_still_missing
echo.
echo [錯誤] 執行完成但仍找不到 data\indiegala.db，請檢查 fetch_data.py 輸出。
pause
exit /b 1

:start_server
echo.
echo 正在啟動 IndieGala 跨區比價伺服器...
%PYTHON_CMD% server.py %*
set "EXIT_CODE=%errorlevel%"
if "%EXIT_CODE%"=="0" goto :done

echo.
echo [提示] 伺服器異常結束（錯誤碼：%EXIT_CODE%）。
pause

:done
exit /b %EXIT_CODE%
