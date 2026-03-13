# test-automation-mcp

A Model Context Protocol (MCP) server for test automation analysis built with Python and FastMCP.

## Features

- Run a single test (`run_test`)
- Run a suite by marker (`run_test_suite`)
- Parse failed tests from XML reports (`get_failed_tests`)
- Compare expected vs actual JSON payloads (`compare_json`)
- Search logs with timestamp extraction (`search_logs`)
- Analyze a specific test failure using report + logs (`analyze_test_failure`)
- Suggest API test cases from schema (`suggest_test_cases`)

All tools return structured JSON in the shape:

```json
{
  "ok": true,
  "data": { ... }
}
```

or

```json
{
  "ok": false,
  "error": {
    "code": "validation_error",
    "message": "..."
  }
}
```

## Project Structure

```text
test-automation-mcp/
  mcp_server.py
  tools/
    run_tests.py
    report_parser.py
    json_compare.py
    log_analyzer.py
  reports/
  logs/
    app.log
  test-data/
```

## Prerequisites

- Python 3.10+
- `fastmcp`
- `pytest` (for running tests)

Install dependencies:

```bash
pip install fastmcp pytest
```

## Run the MCP server

```bash
python mcp_server.py
```

## Tool Details

### `run_test(test_name: str)`
Runs `pytest` with `-k <test_name>` and writes JUnit XML to `reports/`.

### `run_test_suite(suite_name: str)`
Runs `pytest` with `-m <suite_name>` and writes JUnit XML to `reports/`.

### `get_failed_tests()`
Parses the latest XML report in `reports/` and returns failed/error tests with:

- `test_name`
- `status`
- `duration`
- `error_message`

### `compare_json(expected_json: str, actual_json: str)`
Structured JSON diff:

- `missing_fields`
- `different_values`
- `unexpected_fields`

### `search_logs(keyword: str)`
Searches `logs/app.log` and returns:

- `matching lines`
- `timestamps` (if detected)

### `analyze_test_failure(test_name: str)`
Combines report parsing and log search to return probable failure context.

### `suggest_test_cases(api_schema: str)`
Accepts OpenAPI-like schema JSON and returns suggested positive/negative/auth test scenarios.

## Security Controls

- Strict validation for `test_name` and `suite_name` (`[A-Za-z0-9_.:-]{1,128}`)
- No shell execution (`subprocess.run` with argument list, `shell=False`)
- Safe workspace path handling for report/log directories
- Bounded keyword length for log search

## Connect to Claude Desktop

Add this MCP server entry in your Claude Desktop MCP config (example):

```json
{
  "mcpServers": {
    "test-automation-mcp": {
      "command": "python",
      "args": ["/ABSOLUTE/PATH/TO/test-automation-mcp/mcp_server.py"]
    }
  }
}
```

Replace with your absolute path.

## Test with MCP Inspector

You can run inspector against this server process. Example:

```bash
npx @modelcontextprotocol/inspector python /ABSOLUTE/PATH/TO/test-automation-mcp/mcp_server.py
```

In the Inspector UI, invoke tools and verify JSON responses.

## Notes

- XML parser supports JUnit-style `testsuite/testsuites` and basic TestNG `test-method` nodes.
- `logs/app.log` is created automatically if missing.
