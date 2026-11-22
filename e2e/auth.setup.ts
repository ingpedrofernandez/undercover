import { expect, test as setup } from "@playwright/test";

setup("a handler signs in", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL("/sign-in");
  await page.getByLabel("Email").fill("dana.whitfield@undercover.example");
  await page.getByLabel("Password").fill("stand-in-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(
    page.getByRole("banner").getByText("Dana Whitfield"),
  ).toBeVisible();
  await page.context().storageState({ path: "e2e/.auth/handler.json" });
});
