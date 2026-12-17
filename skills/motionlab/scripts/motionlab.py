"""Motion Lab. Import call, capabilities and schema, or use this CLI."""
import argparse
import json
import math
from pathlib import Path
import struct
import sys
import zlib

import ml_core
from audit_motion import unique_object
from ml_contract import API_VERSION, LIMITS, METHODS, VERSION, capabilities, schema

__all__ = ["call", "capabilities", "schema", "API_VERSION", "VERSION"]
HANDLERS = {
    "model.inspect": ml_core.inspect_model,
    "preview.create": ml_core.preview,
    "review.replay": ml_core.replay,
    "review.revise": ml_core.revise,
    "markers.audit": ml_core.audit_markers,
}


def failure(code, message):
    return dict(apiVersion=API_VERSION, ok=False, error=dict(code=code, message=message))


def valid(value, rule):
    kind = rule["type"]
    if isinstance(kind, list):
        return any(valid(value,dict(rule,type=k)) for k in kind)
    if kind=="string":
        return isinstance(value,str) and rule.get("minLength",0)<=len(value)<=rule.get("maxLength",math.inf) and (
            "enum" not in rule or value in rule["enum"])
    if kind=="boolean":
        return type(value) is bool
    if kind=="object":
        return isinstance(value,dict)
    if kind=="array":
        return (isinstance(value,list) and len(value)>=rule.get("minItems",0)
                and all(valid(v,rule["items"]) for v in value)
                and (not rule.get("uniqueItems") or len(set(value))==len(value)))
    if kind=="integer" and type(value) is not int:
        return False
    return (kind in ("number","integer") and type(value) in (float,int) and math.isfinite(value)
            and rule.get("minimum",-math.inf)<=value<=rule.get("maximum",math.inf)
            and value>rule.get("exclusiveMinimum",-math.inf))


def arguments(params, rule):
    if not isinstance(params,dict):
        raise ValueError("params must be an object")
    for key in rule["required"]:
        if key not in params:
            raise ValueError(f"Missing parameter {key}")
    args = {}
    for key, value in params.items():
        field = rule["properties"].get(key)
        if not field:
            raise ValueError(f"Unknown parameter {key}")
        if not valid(value,field):
            raise ValueError(f"Invalid {key}. {field.get('description',field['type'])}")
        if field.get("format")=="path" or (key=="state" and isinstance(value,str)):
            value = Path(value)
        args[key] = value
    for key, field in rule["properties"].items():
        if "default" in field:
            args.setdefault(key,field["default"])
    return args


def call(request):
    """Run one trusted local request. Returns a JSON-compatible success or error object."""
    if not isinstance(request,dict) or set(request)!={"apiVersion","method","params"}:
        return failure("invalid_request","Expected apiVersion, method and params")
    if type(request["apiVersion"]) is not int or request["apiVersion"]!=API_VERSION:
        return failure("unsupported_version",f"Expected apiVersion {API_VERSION}")
    method = request["method"]
    if not isinstance(method,str) or method not in METHODS:
        return failure("unknown_method","See capabilities for supported methods")
    if method not in HANDLERS:
        return failure("wrong_runtime","This operation needs a running viewer")
    try:
        args = arguments(request["params"], METHODS[method]["params"])
    except (ValueError,TypeError,OverflowError) as error:
        return failure("invalid_params",str(error))
    try:
        result = HANDLERS[method](**args)
        return dict(apiVersion=API_VERSION,method=method,ok=True,result=result)
    except FileExistsError as error:
        return failure("output_exists",str(error))
    except FileNotFoundError as error:
        return failure("not_found",str(error))
    except OSError as error:
        return failure("io_error",str(error))
    except (ValueError,TypeError,KeyError,IndexError,struct.error,ArithmeticError,
            AttributeError,EOFError,zlib.error,RecursionError) as error:
        return failure("invalid_data",str(error) or "Invalid input")


def parser():
    cli = argparse.ArgumentParser(description="Motion Lab offline motion review")
    cli.add_argument("--version",action="version",version=VERSION)
    sub = cli.add_subparsers(dest="command", required=True)
    for name in ("capabilities","schema","call"):
        p = sub.add_parser(name,help={"capabilities":"List supported operations and limits",
            "schema":"Read a JSON Schema","call":"Execute a local JSON request from a file or stdin"}[name])
        if name=="schema":
            p.add_argument("name",choices=("request","response","review"))
        elif name=="call":
            p.add_argument("file",nargs="?",default="-")
        else:
            p.add_argument("--json",action="store_true",help="Machine-readable output (default)")
    for method, spec in METHODS.items():
        if spec["runtime"]!="local":
            continue
        p = sub.add_parser(spec["cli"],help=spec["summary"],description=spec["summary"],
                           argument_default=argparse.SUPPRESS)
        p.set_defaults(method=method)
        rule = spec["params"]
        for key, field in rule["properties"].items():
            options = {"help":field.get("description",key)}
            if key==spec["positional"]:
                p.add_argument(key,**options)
                continue
            flags = ["--"+key.replace("_","-")]
            if key=="output":
                flags.insert(0,"-o")
            if field["type"]=="boolean":
                options.update(action="store_true")
            if field["type"]=="array":
                options.update(action="append")
            if field["type"] in ("integer","number"):
                options.update(type=int if field["type"]=="integer" else float)
            if "enum" in field:
                options.update(choices=field["enum"])
            p.add_argument(*flags,required=key in rule["required"],**options)
    return cli


def read_json(path, limit):
    def reject(value):
        raise ValueError(f"Invalid JSON number {value}")
    if path=="-":
        data = sys.stdin.buffer.read(limit+1)
    else:
        with Path(path).open("rb") as stream:
            data = stream.read(limit+1)
    if len(data)>limit:
        raise ValueError(f"Input exceeds {limit} bytes")
    return json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique_object, parse_constant=reject)


def main():
    args = vars(parser().parse_args())
    command = args.pop("command")
    if command=="capabilities":
        print(json.dumps(capabilities()))
        return 0
    if command=="schema":
        print(json.dumps(schema(args["name"])))
        return 0
    try:
        if command=="call":
            response = call(read_json(args["file"],LIMITS["requestBytes"]))
        else:
            method = args.pop("method")
            if args.get("state")=="-":
                args["state"] = read_json("-",LIMITS["reviewBytes"])
                if not isinstance(args["state"],dict):
                    raise ValueError("Expected a selection object")
            response = call(dict(apiVersion=API_VERSION,method=method,params=args))
    except (OSError,ValueError,RecursionError) as error:
        response = failure("invalid_request",str(error))
    if command=="call":
        print(json.dumps(response,allow_nan=False))
        return 0 if response["ok"] else 2
    if not response["ok"]:
        print(json.dumps(dict(error=response["error"]["message"])),file=sys.stderr)
        return 2
    print(json.dumps(response["result"],allow_nan=False))
    return 1 if command=="audit" and not response["result"]["passed"] else 0


if __name__=="__main__":
    raise SystemExit(main())
