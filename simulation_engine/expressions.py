"""Arithmetic formulas from untrusted recipes. Only an allowlisted syntax tree is ever compiled."""
import ast
import math

MAX_LENGTH, MAX_NODES = 400, 120


def _clip(x, low, high):
    return min(max(x, low), high)


def _power(base, exponent):
    return math.pow(base, exponent)  # floats only: overflows raise instead of building huge integers


FUNCTIONS = {"min": min, "max": max, "abs": abs, "exp": math.exp, "log": math.log, "sqrt": math.sqrt,
             "floor": math.floor, "ceil": math.ceil, "round": round, "clip": _clip}
_ALLOWED = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp, ast.Call, ast.Name,
            ast.Constant, ast.Load, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow,
            ast.USub, ast.UAdd, ast.Not, ast.And, ast.Or, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)


class FormulaError(ValueError):
    pass


class _Rewrite(ast.NodeTransformer):
    def visit_BinOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, ast.Pow):
            return ast.Call(ast.Name("_power", ast.Load()), [node.left, node.right], [])
        return node

    def visit_Constant(self, node):
        return ast.Constant(float(node.value))


class Formula:
    def __init__(self, text: str, names: set):
        if not isinstance(text, str) or not 0 < len(text) <= MAX_LENGTH:
            raise FormulaError(f"formula must be 1 to {MAX_LENGTH} characters")
        try:
            tree = ast.parse(text, mode="eval")
        except (SyntaxError, ValueError, RecursionError) as exc:
            raise FormulaError(f"cannot parse '{text}': {exc}") from None
        nodes = list(ast.walk(tree))
        if len(nodes) > MAX_NODES:
            raise FormulaError(f"'{text}' is too complex")
        called = {id(n.func) for n in nodes if isinstance(n, ast.Call)}
        for node in nodes:
            if not isinstance(node, _ALLOWED):
                raise FormulaError(f"'{text}': {type(node).__name__} is not allowed")
            if isinstance(node, ast.Constant) and (type(node.value) not in (int, float, bool)
                                                   or abs(node.value) > 1e15):
                raise FormulaError(f"'{text}': only ordinary numbers are allowed")
            if isinstance(node, ast.Call):
                if not (isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS) or node.keywords:
                    raise FormulaError(f"'{text}': only {', '.join(FUNCTIONS)} can be called")
            elif isinstance(node, ast.Name) and id(node) not in called and node.id not in names:
                raise FormulaError(f"'{text}': unknown name '{node.id}'")
        self.text = text
        self.names = {n.id for n in nodes if isinstance(n, ast.Name) and id(n) not in called}
        self._code = compile(ast.fix_missing_locations(_Rewrite().visit(tree)), "<formula>", "eval")

    def __call__(self, values: dict) -> float:
        try:
            # eval is safe here: the code object was compiled only after every syntax node passed the allowlist
            # above (no attributes, subscripts, strings, comprehensions or unknown calls), with no builtins.
            result = float(eval(self._code, {"__builtins__": {}, "_power": _power, **FUNCTIONS}, values))
        except (ArithmeticError, ValueError, TypeError) as exc:
            raise FormulaError(f"'{self.text}' failed: {exc}") from None
        if not math.isfinite(result):
            raise FormulaError(f"'{self.text}' produced a non-finite number")
        return result
