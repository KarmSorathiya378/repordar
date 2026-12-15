@echo off
rem Compatibility entry point. One scheduler owns the request budget and deduplication.
call "%~dp0run_crawl.bat" %*
