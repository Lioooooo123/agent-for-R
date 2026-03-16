from app.models.schemas import RetrievalHit


class KeywordRetriever:
    def __init__(self) -> None:
        self._knowledge = [
            RetrievalHit(
                title="统计学习方法",
                section="回归分析",
                snippet="当目标变量为连续数值时，线性回归可用于解释自变量与因变量的线性关系。",
                score=0.92,
            ),
            RetrievalHit(
                title="R for Data Science",
                section="数据导入",
                snippet="CSV 数据通常使用 read.csv 导入；Excel 文件可借助 readxl::read_excel 读取。",
                score=0.88,
            ),
            RetrievalHit(
                title="R 官方文档",
                section="t.test",
                snippet="t.test 可用于比较两个组的均值差异，需要关注样本独立性与方差假设。",
                score=0.85,
            ),
            RetrievalHit(
                title="应用多元统计分析",
                section="相关性",
                snippet="当需要考察两个连续变量的线性相关程度时，可考虑 Pearson 相关系数。",
                score=0.81,
            ),
        ]

    def search(self, query: str, top_k: int = 3) -> list[RetrievalHit]:
        tokens = {token for token in query.lower().replace("，", " ").replace(",", " ").split() if token}
        ranked: list[tuple[float, RetrievalHit]] = []
        for hit in self._knowledge:
            haystack = f"{hit.title} {hit.section} {hit.snippet}".lower()
            overlap = sum(1 for token in tokens if token in haystack)
            score = hit.score + overlap * 0.05
            ranked.append((score, hit))
        ranked.sort(key=lambda item: item[0], reverse=True)
        return [hit.model_copy(update={"score": round(score, 3)}) for score, hit in ranked[:top_k]]


retriever = KeywordRetriever()

