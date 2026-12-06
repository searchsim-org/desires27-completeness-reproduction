def matching(left, right):
    neighbor = [[j for j, b in enumerate(right) if a.intersection(b)] for a in left]
    paired = {}

    def assign(i, seen):
        for j in neighbor[i]:
            if j in seen:
                continue
            seen.add(j)
            if j not in paired or assign(paired[j], seen):
                paired[j] = i
                return True
        return False

    for i in range(len(left)):
        assign(i, set())
    return len(paired)


def overlap(a, b, allowed):
    graph = {}
    for x in a:
        for y in b:
            if x["decision"] != "additional" or y["decision"] != "additional":
                continue
            if not set(x["witnesses"]).intersection(y["witnesses"], allowed):
                continue
            common = set(x["candidates"]) & set(y["candidates"])
            if common:
                graph[id(x), id(y)] = len(graph)
    return matching(
        [{k for (i, j), k in graph.items() if i == id(x)} for x in a],
        [{k for (i, j), k in graph.items() if j == id(y)} for y in b],
    )
