import { expect, test } from "@playwright/test";

test("a senior handler changes a setting through the dialog", async ({
  page,
}) => {
  await page.goto("/settings");
  const limit = page.getByLabel("Spending limit per round");
  await expect(limit).toHaveValue("0.5");
  await limit.fill("0.6");
  await page.getByRole("button", { name: "Save changes" }).click();
  const dialog = page.getByRole("dialog");
  await expect(
    dialog.getByText("Spending limit per round: $0.50 to $0.60"),
  ).toBeVisible();
  await dialog.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText(/Last changed by Dana Whitfield/)).toBeVisible();

  await page.reload();
  await expect(page.getByLabel("Spending limit per round")).toHaveValue("0.6");
  await expect(page.getByText(/Last changed by Dana Whitfield/)).toBeVisible();
});

test("the theme switch changes the colors and is remembered", async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/settings");
  const background = () =>
    page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  await expect.poll(background).toBe("rgb(240, 244, 245)");

  await page.getByRole("radio", { name: "Dark" }).click();
  await expect.poll(background).toBe("rgb(4, 35, 46)");
  await page.reload();
  await expect(page.getByRole("radio", { name: "Dark" })).toBeChecked();
  await expect.poll(background).toBe("rgb(4, 35, 46)");

  await page.getByRole("radio", { name: "Same as this computer" }).click();
  await expect.poll(background).toBe("rgb(240, 244, 245)");
});
