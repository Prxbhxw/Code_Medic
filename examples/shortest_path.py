import heapq

INF = float('inf')
MOD = 10**9 + 7


def shortest_path(n, edges, source):
    graph = [[] for _ in range(n)]
    if not 0 <= source < n:
        raise ValueError("Invalid source")
    for u, v, w in edges:
        if not (0 <= u < n and 0 <= v < n):
            raise ValueError("Vertex outside the graph")
        if w <= 0:
            raise ValueError("Counting requires positive weights")
        graph[u].append((v, w))

    dist = [INF] * n
    parent = [-1] * n
    ways = [0] * n
    pq = []
    dist[source] = 0
    ways[source] = 1
    heapq.heappush(pq, (0, source))

    while pq:
        d, u = heapq.heappop(pq)
        if d != dist[u]:
            continue
        for v, weight in graph[u]:
            new_dist = d + weight
            if new_dist < dist[v]:
                dist[v] = new_dist
                parent[v] = u
                ways[v] = ways[u]
                heapq.heappush(pq, (new_dist, v))
            elif new_dist == dist[v]:
                ways[v] = (ways[v] + ways[u]) % MOD

    paths = []
    for i in range(n):
        path = []
        node = i
        while node != -1:
            path.append(node)
            node = parent[node]
        paths.append(path[::-1] if path[-1] == source else [])

    print("\nShortest Distances:")
    for i in range(n):
        print(source, "->", i, "=", dist[i])
    print("\nNumber of Shortest Paths:")
    for i in range(n):
        print(i, ":", ways[i])
    print("\nPaths:")
    for i in range(n):
        print(i, ":", paths[i])


if __name__ == "__main__":
    n = 6
    edges = [
        (0, 1, 4), (0, 2, 2), (1, 2, 1), (1, 3, 5),
        (2, 3, 8), (2, 4, 10), (3, 5, 2), (4, 5, 3)
    ]
    source = 0
    shortest_path(n, edges, source)
