import { useQuery } from "@tanstack/react-query";
import { agent, type MemoryFact, type Page } from "web-shared";

export const MEMORY_KEY = ["memories"];

export const useMemories = () =>
  useQuery({
    queryKey: MEMORY_KEY,
    queryFn: ({ signal }) => agent<Page<MemoryFact>>("/memories", { signal }),
  });
