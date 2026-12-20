import { BrowserRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LanguageProvider } from "./i18n/LanguageContext";
import { AppLayout } from "./layouts/AppLayout";
import { SharedViewPage } from "./pages/SharedViewPage";
import { WorkspacePage } from "./pages/WorkspacePage";
import { TimelinePage } from "./pages/TimelinePage";
import { AskPage } from "./pages/AskPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
    },
  },
});

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <LanguageProvider>
        <BrowserRouter>
          <AppLayout>
            <Routes>
              <Route path="/" element={<WorkspacePage />} />
              <Route path="/timeline" element={<TimelinePage />} />
              <Route path="/ask" element={<AskPage />} />
              <Route path="/shared" element={<SharedViewPage />} />
              <Route path="/shared/:token" element={<SharedViewPage />} />
            </Routes>
          </AppLayout>
        </BrowserRouter>
      </LanguageProvider>
    </QueryClientProvider>
  );
}
