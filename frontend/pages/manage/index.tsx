"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/router";

interface KeyUsage {
  id: string;
  prefix: string;
  email: string;
  plan: string;
  requests: number;
  daily_limit: number;
}

interface Usage {
  date: string;
  keys: KeyUsage[];
}

export default function AdminDashboard() {
  const router = useRouter();
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const [adminToken, setAdminToken] = useState<string | null>(null);
  const [usage, setUsage] = useState<Usage>({ date: "", keys: [] });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = sessionStorage.getItem("admin_token");
    if (!token) {
      router.push("/manage/login");
    } else {
      setAdminToken(token);
      const baseUrl = process.env.NEXT_PUBLIC_API_URL;
      // The token goes in the Authorization header: the API refuses credentials in URLs.
      fetch(`${baseUrl}/api/admin/usage`, { headers: { Authorization: `Bearer ${token}` } })
        .then(res => {
          if (!res.ok) throw new Error(String(res.status));
          return res.json();
        })
        .then((data: Usage) => {
          setUsage(data);
          setLoading(false);
        })
        .catch(() => {
          sessionStorage.removeItem("admin_token");
          alert("Couldn't load usage. Check the admin token and that the API is reachable.");
          router.push("/manage/login");
        });
    }
  }, [router]);

  if (loading) return <p className="p-8">Loading...</p>;

  return (
    <div className="p-8">
      <h1 className="text-2xl font-bold mb-4">Admin Dashboard</h1>
      <h2 className="text-lg font-semibold mb-2">API key usage ({usage.date || "today"}, UTC)</h2>
      <table className="table-auto w-full border border-gray-300">
        <thead>
          <tr className="bg-gray-100">
            <th className="text-left p-2 border">Key</th>
            <th className="text-left p-2 border">Email</th>
            <th className="text-left p-2 border">Plan</th>
            <th className="text-left p-2 border">Requests</th>
          </tr>
        </thead>
        <tbody>
          {usage.keys.map((k) => (
            <tr key={k.id}>
              <td className="p-2 border text-sm font-mono">{k.prefix}…</td>
              <td className="p-2 border text-sm break-all">{k.email}</td>
              <td className="p-2 border text-sm">{k.plan}</td>
              <td className="p-2 border text-sm">{k.requests} / {k.daily_limit}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
