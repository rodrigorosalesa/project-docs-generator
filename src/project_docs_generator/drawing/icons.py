"""Icon catalogue and colours, shared by architecture diagrams and workflows.

One colour per category, used everywhere for that thing: zone border and tint, card
border, icon, arrow and story step. Colours follow the AWS architecture icon
categories so AWS icons look native; tints are derived, not hand-picked.

Every icon name is rendered by `pdiagram icons` so it can be checked by eye in draw.io.
"""

from __future__ import annotations

import re

# category -> main colour (border, icon, arrows). Tints are computed with tint().
CATEGORY_COLOR = {
    "client": "#2563EB",       # people, apps and services that call the system
    "entry": "#8C4FFF",        # load balancers, API gateways, CDN, DNS
    "network": "#7AA116",      # VPC, subnets, NAT
    "compute": "#ED7100",      # containers, functions, servers
    "data": "#C925D1",         # databases, caches
    "storage": "#7AA116",      # object and file storage
    "integration": "#E7157B",  # queues, topics, events, email, workflows
    "observe": "#E7157B",      # monitoring, logs, alarms, config
    "security": "#DD344C",     # identity, keys, secrets, firewalls
    "ai": "#01A88D",           # models, ML platforms, AI services
    "analytics": "#8C4FFF",    # pipelines, query engines, streaming
    "devops": "#C925D1",       # source control, CI/CD, registries
    "external": "#232F3E",     # systems outside the platform
    "business": "#232F3E",     # people and paperwork (workflows draw these in the brand's primary colour)
}

# component kind -> default category
KIND_CATEGORY = {
    "client": "client", "gateway": "entry", "service": "compute", "worker": "compute",
    "function": "compute", "job": "compute", "pipeline": "analytics", "model": "ai",
    "store": "data", "queue": "integration", "external": "external",
}

# name -> (style kind, draw.io value, category)
#   res   = AWS service icon: filled square in the category colour, white glyph
#   shape = outline glyph (people, devices, generic things), drawn in the category colour
#   stencil = any draw.io built-in shape, by its full name (business icons from other libraries)
ICONS: dict[str, tuple[str, str, str]] = {
    # entry / networking
    "alb": ("res", "elastic_load_balancing", "entry"),
    "api_gateway": ("res", "api_gateway", "entry"),
    "cloudfront": ("res", "cloudfront", "entry"),
    "route_53": ("res", "route_53", "entry"),
    "vpc": ("res", "vpc", "network"),
    # compute
    "ecs": ("res", "ecs", "compute"),
    "fargate": ("res", "fargate", "compute"),
    "eks": ("res", "eks", "compute"),
    "lambda": ("res", "lambda", "compute"),
    "ec2": ("res", "ec2", "compute"),
    "batch": ("res", "batch", "compute"),
    "ecr": ("res", "ecr", "compute"),
    # data / storage
    "dynamodb": ("res", "dynamodb", "data"),
    "rds": ("res", "rds", "data"),
    "aurora": ("res", "aurora", "data"),
    "elasticache": ("res", "elasticache", "data"),
    "redshift": ("res", "redshift", "analytics"),
    "s3": ("res", "s3", "storage"),
    "efs": ("res", "elastic_file_system", "storage"),
    # integration
    "sqs": ("res", "sqs", "integration"),
    "sns": ("res", "sns", "integration"),
    "eventbridge": ("res", "eventbridge", "integration"),
    "step_functions": ("res", "step_functions", "integration"),
    "ses": ("res", "simple_email_service", "integration"),
    "mq": ("res", "mq", "integration"),
    # analytics
    "glue": ("res", "glue", "analytics"),
    "athena": ("res", "athena", "analytics"),
    "kinesis": ("res", "kinesis", "analytics"),
    "firehose": ("res", "kinesis_data_firehose", "analytics"),
    "opensearch": ("res", "elasticsearch_service", "analytics"),
    "quicksight": ("res", "quicksight", "analytics"),
    # ai
    "bedrock": ("res", "bedrock", "ai"),
    "sagemaker": ("res", "sagemaker", "ai"),
    "comprehend": ("res", "comprehend", "ai"),
    "textract": ("res", "textract", "ai"),
    # security
    "cognito": ("res", "cognito", "security"),
    "iam": ("res", "identity_and_access_management", "security"),
    "kms": ("res", "key_management_service", "security"),
    "secrets_manager": ("res", "secrets_manager", "security"),
    "waf": ("res", "waf", "security"),
    # observe
    "cloudwatch": ("res", "cloudwatch_2", "observe"),
    "cloudtrail": ("res", "cloudtrail", "observe"),
    "cloudformation": ("res", "cloudformation", "observe"),
    "systems_manager": ("res", "systems_manager", "observe"),
    # devops
    "codepipeline": ("res", "codepipeline", "devops"),
    "codebuild": ("res", "codebuild", "devops"),
    # generic glyphs
    "users": ("shape", "users", "client"),
    "user": ("shape", "user", "client"),
    "client": ("shape", "client", "client"),
    "mobile": ("shape", "mobile_client", "client"),
    "internet": ("shape", "internet_alt2", "external"),
    "server": ("shape", "traditional_server", "compute"),
    "database": ("shape", "generic_database", "data"),
    "documents": ("shape", "documents", "storage"),
    "alarm": ("shape", "alarm", "observe"),
    "logs": ("shape", "logs", "observe"),
    "container": ("shape", "container_1", "compute"),
    "endpoint": ("shape", "endpoint", "entry"),
    "role": ("shape", "role", "security"),
    "key": ("shape", "data_encryption_key", "security"),
    # business: for workflow steps people recognise (each one checked by eye in `pworkflow icons`)
    "email": ("shape", "email_2", "business"),
    "approve": ("stencil", "mxgraph.gcp2.check", "business"),
    "reject": ("stencil", "mxgraph.basic.x", "business"),
    "clock": ("stencil", "mxgraph.office.concepts.clock", "business"),
    "calendar": ("stencil", "mxgraph.gmdl.calendar", "business"),
    "ticket": ("stencil", "mxgraph.veeam2.tag", "business"),
    "chat": ("stencil", "mxgraph.gmdl.chat", "business"),
    "form": ("shape", "checklist", "business"),
    "payment": ("shape", "bank", "business"),
    "team": ("stencil", "mxgraph.office.users.meeting", "business"),
    "support": ("stencil", "mxgraph.office.devices.headset", "business"),
}

# Words in a component's runs_on / name -> icon. First match wins, so specific first.
GUESS = [
    (r"fargate", "fargate"), (r"\beks\b|kubernetes", "eks"), (r"\becs\b", "ecs"),
    (r"lambda", "lambda"), (r"\bec2\b", "ec2"), (r"\bbatch\b", "batch"), (r"\becr\b", "ecr"),
    (r"dynamo", "dynamodb"), (r"aurora", "aurora"), (r"postgres|mysql|\brds\b", "rds"),
    (r"redis|elasticache|memcache", "elasticache"), (r"redshift", "redshift"),
    (r"\bs3\b|bucket", "s3"), (r"\befs\b", "efs"),
    (r"\bsqs\b|queue", "sqs"), (r"\bsns\b|topic", "sns"), (r"eventbridge", "eventbridge"),
    (r"step functions", "step_functions"), (r"\bses\b|email service", "ses"),
    (r"\bglue\b", "glue"), (r"athena", "athena"), (r"firehose", "firehose"), (r"kinesis", "kinesis"),
    (r"opensearch|elasticsearch", "opensearch"), (r"quicksight", "quicksight"),
    (r"bedrock", "bedrock"), (r"sagemaker", "sagemaker"), (r"comprehend", "comprehend"),
    (r"textract", "textract"),
    (r"cognito", "cognito"), (r"\biam\b", "iam"), (r"\bkms\b", "kms"), (r"secrets", "secrets_manager"),
    (r"\bwaf\b", "waf"),
    (r"alarm", "alarm"), (r"cloudwatch", "cloudwatch"), (r"cloudtrail", "cloudtrail"),
    (r"cloudformation|\bcdk\b", "cloudformation"),
    (r"\balb\b|\belb\b|load balancer", "alb"), (r"api gateway", "api_gateway"),
    (r"cloudfront|\bcdn\b", "cloudfront"), (r"route ?53|\bdns\b", "route_53"),
    (r"codepipeline", "codepipeline"), (r"codebuild", "codebuild"),
]

KIND_DEFAULT_ICON = {
    "client": "users", "gateway": "endpoint", "service": "container", "worker": "container",
    "function": "lambda", "job": "batch", "pipeline": "glue", "model": "bedrock",
    "store": "database", "queue": "sqs",
}


def guess_icon(component: dict) -> str | None:
    """Icon name for a component: explicit `icon`, else from runs_on/name, else by kind.

    Returns None for externals without a recognisable service: they get a text chip.
    """
    if component.get("icon"):
        return str(component["icon"])
    text = f"{component.get('runs_on', '')} {component.get('name', '')}".lower()
    for pattern, icon in GUESS:
        if re.search(pattern, text):
            return icon
    return KIND_DEFAULT_ICON.get(str(component.get("kind")))


def category_of(component: dict, icon: str | None) -> str:
    """Colour category: explicit `category`, external stays external, else the icon's, else by kind."""
    if component.get("category") in CATEGORY_COLOR:
        return str(component["category"])
    kind = str(component.get("kind"))
    if kind in ("external", "client"):
        return KIND_CATEGORY[kind]
    if icon in ICONS:
        return ICONS[icon][2]
    return KIND_CATEGORY.get(kind, "compute")


def tint(hex_color: str, strength: float = 0.07) -> str:
    """Very light version of a colour for zone backgrounds."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    mix = lambda c: round(255 - (255 - c) * strength)  # noqa: E731
    return f"#{mix(r):02X}{mix(g):02X}{mix(b):02X}"


def icon_style(name: str, color: str) -> str:
    kind, value, _ = ICONS[name]
    base = "sketch=0;outlineConnect=0;dashed=0;html=1;aspect=fixed;"
    if kind == "res":
        return (base + f"fillColor={color};strokeColor=#FFFFFF;gradientColor=none;"
                f"shape=mxgraph.aws4.resourceIcon;resIcon=mxgraph.aws4.{value};")
    if kind == "stencil":
        return base + f"fillColor={color};strokeColor=none;gradientColor=none;pointerEvents=1;shape={value};"
    return base + f"fillColor={color};strokeColor=none;gradientColor=none;pointerEvents=1;shape=mxgraph.aws4.{value};"


def chip_text(component: dict) -> str:
    """Short label for a text chip (external systems without an icon): SNOW, SPLK, SES..."""
    if component.get("chip"):
        return str(component["chip"])[:6].upper()
    words = re.findall(r"[A-Za-z0-9]+", str(component.get("name") or component.get("id")))
    if len(words) == 1:
        return words[0][:4].upper()
    return "".join(w[0] for w in words[:4]).upper()
