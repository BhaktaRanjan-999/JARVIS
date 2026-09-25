# Guide: Creating New Skills & Tools for JARVIS

This guide walks through creating and registering a new skill in JARVIS.

---

## 1. Skill Anatomy

Every skill or tool in JARVIS inherits from `app.tools.base.BaseTool` and requires:
1. `name`: Unique alphanumeric identifier (snake_case).
2. `description`: Clear English explanation of what the tool accomplishes (used by LLMs for function calling).
3. `required_permission`: The minimum `PermissionLevel` required (`READ`, `SAFE_EXECUTE`, `CONFIRM_REQUIRED`, etc.).
4. `input_schema`: A `pydantic.BaseModel` subclass defining and validating input arguments.
5. `execute(params)`: Method containing execution logic, returning a `ToolResult`.

---

## 2. Step-by-Step Example: Calculator Tool

### Step 1: Define Input Schema & Tool Class
Create `app/tools/builtin/calculator.py`:

```python
from pydantic import BaseModel, Field
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult


class CalculatorInput(BaseModel):
    operation: str = Field(..., description="Operation: 'add', 'subtract', 'multiply', 'divide'")
    a: float = Field(..., description="First operand")
    b: float = Field(..., description="Second operand")


class CalculatorTool(BaseTool):
    """Safe basic arithmetic tool."""

    @property
    def name(self) -> str:
        return "calculator"

    @property
    def description(self) -> str:
        return "Performs safe basic arithmetic operations on two numbers."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> type[BaseModel]:
        return CalculatorInput

    def execute(self, params: CalculatorInput) -> ToolResult:
        op = params.operation.lower()
        if op == "add":
            return ToolResult.ok(data={"result": params.a + params.b})
        elif op == "subtract":
            return ToolResult.ok(data={"result": params.a - params.b})
        elif op == "multiply":
            return ToolResult.ok(data={"result": params.a * params.b})
        elif op == "divide":
            if params.b == 0:
                return ToolResult.fail("Division by zero is undefined.")
            return ToolResult.ok(data={"result": params.a / params.b})
        else:
            return ToolResult.fail(f"Unsupported operation '{op}'")
```

### Step 2: Register Tool in Lifecycle
In `app/core/lifecycle.py`, add registration in `_initialize_core_services`:

```python
from app.tools.builtin.calculator import CalculatorTool

# Inside _initialize_core_services:
self.container.tool_registry.register(CalculatorTool())
```

### Step 3: Write Unit Test
Create a test in `tests/test_tools.py`:

```python
def test_calculator_tool():
    tool = CalculatorTool()
    res = tool.run({"operation": "multiply", "a": 6, "b": 7})
    assert res.success is True
    assert res.data["result"] == 42
```

---

## 3. Best Practices

- **Zero Arbitrary Execution**: Never pass raw user or LLM strings to `eval()` or unvalidated `subprocess.run()`.
- **Informative Error Messages**: Always use `ToolResult.fail("Clear explanation")` so the LLM or user can understand what failed.
- **Stateless Execution**: Tools should be stateless where possible; persist state in database repositories instead of tool instance attributes.
