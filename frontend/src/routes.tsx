import { lazy, Suspense, type ReactNode } from "react";
import { createBrowserRouter } from "react-router-dom";
import { CardSkeletons } from "./components/Common";
import { Layout } from "./components/Layout";
import Landing from "./pages/Landing";

const LifeEventPage = lazy(() => import("./pages/LifeEventPage"));
const ProfilePage = lazy(() => import("./pages/ProfilePage"));
const ResultsPage = lazy(() => import("./pages/ResultsPage"));
const BrowsePage = lazy(() => import("./pages/BrowsePage"));
const SchemePage = lazy(() => import("./pages/SchemePage"));
const ChecklistPage = lazy(() => import("./pages/ChecklistPage"));
const HouseholdPage = lazy(() => import("./pages/HouseholdPage"));
const HouseholdResultsPage = lazy(() => import("./pages/HouseholdResultsPage"));
const HouseholdChecklistPage = lazy(() => import("./pages/HouseholdChecklistPage"));
const AboutPage = lazy(() => import("./pages/AboutPage"));
const NotFound = lazy(() => import("./pages/NotFound"));

const s = (el: ReactNode) => <Suspense fallback={<CardSkeletons n={3} />}>{el}</Suspense>;

// No route or query parameter ever carries profile values (privacy rule 19).
export const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { path: "/", element: <Landing /> },
      { path: "/start/:eventId", element: s(<LifeEventPage />) },
      { path: "/profile", element: s(<ProfilePage />) },
      { path: "/results", element: s(<ResultsPage />) },
      { path: "/schemes", element: s(<BrowsePage />) },
      { path: "/schemes/:slug", element: s(<SchemePage />) },
      { path: "/checklist", element: s(<ChecklistPage />) },
      { path: "/household", element: s(<HouseholdPage />) },
      { path: "/household/results", element: s(<HouseholdResultsPage />) },
      { path: "/household/checklist", element: s(<HouseholdChecklistPage />) },
      { path: "/about", element: s(<AboutPage />) },
      { path: "*", element: s(<NotFound />) },
    ],
  },
]);
