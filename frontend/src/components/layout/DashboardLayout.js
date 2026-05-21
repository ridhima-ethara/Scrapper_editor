import React from "react";
import Sidebar from "@/components/layout/Sidebar";
import Topbar from "@/components/layout/Topbar";

export default function DashboardLayout({ title, children, noPad }) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-[260px_1fr] min-h-screen bg-[#050505]">
      <Sidebar />
      <div className="flex flex-col min-h-screen overflow-hidden">
        <Topbar title={title} />
        <main className={`flex-1 overflow-y-auto ${noPad ? "" : "p-6"}`}>
          {children}
        </main>
      </div>
    </div>
  );
}
