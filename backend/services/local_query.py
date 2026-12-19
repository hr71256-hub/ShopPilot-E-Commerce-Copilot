"""Conservative local compiler. Unconsumed business conditions go to the language planner."""
import re

from backend.services.query_engine import QueryPlan, Condition


def compile_query(query, catalog):
    text = query.casefold().strip()
    if re.match(r"^(?:please )?(?:delete|remove|add|set|change|update|increase|decrease|clear)\b", text):
        return QueryPlan(action="manual")
    if re.search(r"\b(?:or|unless|except|between|compare|versus|forecast|rated|ratings?|reviews?|returns?|tomorrow)\b", text):
        return None
    groups = []
    plan = QueryPlan()
    def take(pattern):
        nonlocal text
        match = re.search(pattern, text)
        if match:
            text = text[:match.start()] + " " + text[match.end():]
        return match
    def add(field, value, op="eq"):
        groups.append(Condition(field=field, value=str(value), operator=op))

    for amount, word in enumerate(("zero","one","two","three","four","five","six","seven","eight","nine","ten")):
        text=re.sub(r"\b"+word+r"(?=\s+(?:units?|left)\b)",str(amount),text)

    dates=take(r"\bfrom\s+(\d{4}-\d\d-\d\d)\s+(?:to|through)\s+(\d{4}-\d\d-\d\d)\b")
    if dates:
        plan.period,plan.start,plan.end="custom",dates[1],dates[2]
    for wording,period in (
        (r"last month","last_month"),(r"this month","this_month"),(r"(?:last|past) 7 days","last_7_days"),
        (r"(?:last|past) 30 days","last_30_days"),(r"last week","last_week"),(r"this week","this_week"),
        (r"latest (?:recorded |trading )?day","latest_day"),(r"yesterday","yesterday"),(r"today","today")
    ):
        if take(r"\b"+wording+r"\b"):
            plan.period=period
    for pattern,op in (
        (r"\b(?:not out[ -]of[ -]stock|in stock|available now)\b","gt"),
        (r"\b(?:out[ -]of[ -]stock|sold[ -]out|no stock|zero stock|not in stock)\b","eq"),
    ):
        if take(pattern): add("stock",0,op)
    for pattern,field,value in (
        (r"\b(?:high|strong)[ -]demand\b|\bdemand (?:is )?high\b","demand_level","High"),
        (r"\b(?:low|less|weak|little)[ -]demand\b|\bdemand (?:is )?low\b","demand_level","Low"),
        (r"\b(?:increasing|rising|growing) demand\b|\bdemand (?:is )?(?:increasing|rising|growing)\b","demand_trend","Increasing"),
        (r"\b(?:decreasing|declining|falling) demand\b|\bdemand (?:is )?(?:decreasing|declining|falling)\b","demand_trend","Declining"),
        (r"\b(?:steady|stable) demand\b","demand_trend","Stable"),
        (r"\boverstock(?:ed)?\b","stock_status","Overstock"),
        (r"\bslow[ -]moving\b","performance","Slow Moving"),
        (r"\bcritical stock\b","stock_status","Critical"),
    ):
        if take(pattern): add(field,value)
    if re.search(r"\blow (?:in )?stock\b",text):
        return None  # Two allowed statuses require an OR group.
    comparison = r"(at most|at least|under|below|less than|fewer than|more than|over|above|<=|>=|<|>)"
    operators={"at most":"le","at least":"ge","under":"lt","below":"lt","less than":"lt","fewer than":"lt","more than":"gt","over":"gt","above":"gt","<=":"le",">=":"ge","<":"lt",">":"gt"}
    match=take(r"\bstock\s+"+comparison+r"\s*(\d+)")
    if not match:
        match=take(r"\b"+comparison+r"\s*(\d+)\s+(?:units?\s+)?(?:left|in stock|on hand)\b")
    if match: add("stock",match[2],operators[match[1]])
    match=take(r"\bstock\s+(?:is\s+|of\s+|equal to\s+)?(\d+)\b")
    if match: add("stock",match[1])
    match=take(r"(?:(?:price|priced|budget)\s+)?"+comparison+r"\s*(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)")
    unmarked_price = bool(match and not re.search(r"₹|\b(?:rs|inr|price|priced|budget)\b", query, re.I))
    if unmarked_price and re.search(r"\b(?:sold|sales|sell|units|revenue|profit|demand|cost)\b", query, re.I):
        return None
    if match: add("price",match[2].replace(",",""),operators[match[1]])
    rank=take(r"\btop\s+(\d+)\b")
    if rank: plan.limit=int(rank[1])
    if take(r"\b(?:highest|most|top) demand\b"):
        plan.sort_by,plan.limit="sales_recent_7d",plan.limit or 1
    if take(r"\b(?:best[ -]selling|top[ -]selling|most sold)\b"):
        plan.sort_by="period_units" if plan.period!="all" else "units_sold"
        plan.limit=plan.limit or 5

    for field in ("product_id","name","category","supplier"):
        choices=sorted({p[field] for p in catalog},key=len,reverse=True)
        found=[]
        for value in choices:
            if take(r"(?<!\w)"+re.escape(value.casefold())+r"(?!\w)"):
                found.append(value)
        if len(found)>1: return None
        if found: add(field,found[0])

    for word,field in (("profit","profit"),("revenue","revenue"),("margin","profit_margin"),("cost","cost"),("supplier","supplier")):
        if re.search(r"\b"+word+r"\b",text):
            plan.fields.append(field)

    is_sales=bool(re.search(r"\b(?:sold|sell|sales|revenue|profit|orders|aov|average order value)\b",text))
    if is_sales or plan.limit:
        plan.action="sales" if not groups and is_sales else "products"
        for word,group_by in (("categor(?:y|ies)","category"),("regions?","region"),("suppliers?","supplier")):
            if take(r"\b"+word+r"\b"):
                plan.action,plan.group_by="sales",group_by
        if take(r"\b(?:most|highest) revenue\b"):
            plan.sort_by,plan.limit="period_revenue",plan.limit or 1
        if take(r"\b(?:most|highest) profit\b"):
            plan.sort_by,plan.limit="period_profit",plan.limit or 1
        if plan.limit and not plan.sort_by:
            plan.sort_by="period_units"
        if plan.action=="sales" and not plan.limit and plan.group_by=="product":
            plan.group_by="total"
    elif take(r"\bhow many\b"):
        plan.count_only=True
    if take(r"\b(?:business summary|store summary|inventory value|inventory worth)\b"):
        plan.action="summary"

    # Every leftover meaningful condition must be interpreted; never execute a partial plan.
    stopwords = set(("which what who are is of the products product items item things thing in but and have has with "
        "list show me please find tell give all there that those these current currently stock available "
        "how many do does we i you our my for each their on at from to by it can could "
        "units unit sold sell sales did were was revenue profit orders total generated get "
        "average order value aov last latest days day").split())
    remaining=[word for word in re.findall(r"[\w]+",text) if word not in stopwords]
    if remaining:
        if unmarked_price:
            return None
        unresolved = {"not","without","less","more","than","under","above","below","between","demand",
                      "high","low","increasing","decreasing","declining","growing","cheapest","expensive",
                      "margin","reorder","coverage","velocity","forecast","return","review","rating",
                      "compare","except","unless","or","yesterday","tomorrow","month","week","restock","focus","priority","priorities"}
        discovery = bool(re.match(r"^(?:find|search|recommend|i need|i want|looking for)\b",query,re.I))
        if any(word in unresolved or word.isdigit() for word in remaining) or not (discovery or groups):
            return None
        plan.search = " ".join(remaining)
    if not groups and plan.action=="products" and not plan.limit and not plan.count_only and not plan.search:
        return None
    plan.groups=[groups] if groups else []
    try:
        return QueryPlan.model_validate(plan.model_dump())
    except ValueError:
        return None
