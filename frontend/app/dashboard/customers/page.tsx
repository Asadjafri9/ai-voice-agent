"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { Search, Users } from "lucide-react";
import { EmptyState, ErrorState, ListSkeleton, PageHeader, PollStatus } from "@/components/states";
import { Button, Card, CardContent, Input, Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api } from "@/lib/api";
import { formatAddress, formatDateTime } from "@/lib/format";
import type { Customer } from "@/types";

type CustomersResponse = { customers: Customer[]; next_cursor: string | null };

export default function CustomersPage() {
  const [search, setSearch] = useState("");
  const [applied, setApplied] = useState("");
  const [cursor, setCursor] = useState<string | null>(null);
  const [older, setOlder] = useState<Customer[]>([]);
  const [loadingMore, setLoadingMore] = useState(false);

  const fetcher = useCallback(async () => {
    const params = new URLSearchParams({ limit: "25" });
    if (applied) params.set("search", applied);
    const data = await api.get<CustomersResponse>(`/customers?${params}`);
    setCursor(data.next_cursor);
    setOlder([]);
    return data.customers;
  }, [applied]);

  const { data, loading, error, degraded, lastUpdated, refresh } = usePolling(fetcher, 5000, `customers:${applied}`);

  async function loadMore() {
    if (!cursor) return;
    setLoadingMore(true);
    try {
      const params = new URLSearchParams({ limit: "25", cursor });
      if (applied) params.set("search", applied);
      const data = await api.get<CustomersResponse>(`/customers?${params}`);
      setOlder((current) => [...current, ...data.customers]);
      setCursor(data.next_cursor);
    } finally {
      setLoadingMore(false);
    }
  }

  const customers = [...(data ?? []), ...older];

  return (
    <div>
      <PageHeader
        title="Customers"
        description="Callers who shared their contact details with the receptionist."
        actions={<PollStatus lastUpdated={lastUpdated} degraded={degraded} />}
      />

      <form
        className="mb-4 flex max-w-md items-center gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          setApplied(search.trim());
        }}
      >
        <label htmlFor="customer-search" className="sr-only">
          Search customers
        </label>
        <Input
          id="customer-search"
          placeholder="Search by name or phone"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <Button type="submit" variant="outline" aria-label="Search">
          <Search className="h-4 w-4" aria-hidden />
        </Button>
      </form>

      <Card>
        <CardContent className="p-0">
          {loading && !data ? (
            <ListSkeleton />
          ) : error && !data ? (
            <ErrorState message={error} onRetry={refresh} />
          ) : customers.length === 0 ? (
            <EmptyState
              icon={<Users className="h-8 w-8" aria-hidden />}
              title={applied ? "No customers match your search" : "No customers yet"}
              hint={applied ? undefined : "Customer records are created automatically when callers book."}
            />
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Name</TableHead>
                    <TableHead>Phone</TableHead>
                    <TableHead>Address</TableHead>
                    <TableHead>Since</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {customers.map((customer) => (
                    <TableRow key={customer.id}>
                      <TableCell>
                        <Link
                          href={`/dashboard/customers/${customer.id}`}
                          className="font-medium text-primary hover:underline"
                        >
                          {customer.name || "Unknown"}
                        </Link>
                      </TableCell>
                      <TableCell>{customer.phone}</TableCell>
                      <TableCell>{formatAddress(customer.address)}</TableCell>
                      <TableCell>{formatDateTime(customer.created_at)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              {cursor && (
                <div className="border-t p-3 text-center">
                  <Button variant="outline" onClick={loadMore} disabled={loadingMore}>
                    {loadingMore ? "Loading…" : "Load more"}
                  </Button>
                </div>
              )}
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
