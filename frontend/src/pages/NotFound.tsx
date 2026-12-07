import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

export default function NotFound() {
  const { t } = useTranslation();
  return (
    <div className="mx-auto max-w-md py-16 text-center">
      <h1 className="text-4xl font-semibold">{t("notfound.title")}</h1>
      <p className="mt-3 text-muted">{t("notfound.body")}</p>
      <Link to="/" className="btn-primary mt-6">{t("notfound.home")}</Link>
    </div>
  );
}
