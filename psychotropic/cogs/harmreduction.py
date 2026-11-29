import asyncio as aio
from pathlib import Path
from typing import Literal

from discord import File, Interaction
from discord.app_commands import Choice, autocomplete, command, rename
from discord.app_commands import locale_str as _
from discord.ext.commands import Cog
from drawsvg import Drawing, Line, LinearGradient, Rectangle, Text
from resvg_py import svg_to_bytes

from psychotropic.i18n import localize, localize_fmt
from psychotropic.providers import PsychonautWikiEmbed
from psychotropic.providers.pnwiki import PNWikiApi
from psychotropic.providers.tripsit import TripsitApi
from psychotropic.settings import STORAGE_DIR
from psychotropic.utils import setup_cog


class DoseGraphRenderer:
    CACHE_DIR = STORAGE_DIR / "cache/graphs"

    def get_graph_path(
        self, substance_name: str, roa_name: str, figure=Literal["dose", "duration"]
    ):
        return self.CACHE_DIR / f"{substance_name}_{roa_name}_{figure}.png"

    async def render_to_file(self, drawing: Drawing, path: Path) -> Path:
        """Asynchronously render a SVG `Drawing` to the filesystem and return its
        path."""

        def render():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(svg_to_bytes(svg_string=drawing.as_svg()))
            return path

        return await aio.to_thread(render)

    async def render_dose_graph(self, roa: dict, substance: str):
        width, height = 600, 100
        margin = 15
        barw = width - 2 * margin
        barh = height - 3 * margin

        graph = Drawing(width=width, height=height)

        gradient = LinearGradient(margin, 0, margin + barw, 0)
        stops = (
            ("cyan", 0),
            ("cyan", 1),
            ("green", 1),
            ("yellow", 1),
            ("orange", 1),
            ("red", 1),
            ("red", 0),
        )
        for i, stop in enumerate(stops):
            gradient.add_stop(i / (len(stops) - 1), *stop)

        graph.append(
            Rectangle(margin, 0, barw, barh, rx=barh / 2, ry=barh / 2, fill=gradient)
        )

        for i, strength in enumerate(
            ("threshold", "light", "common", "strong", "heavy")
        ):
            dose = roa["dose"][strength]

            # "threshold" and "heavy" refers to bare value, meanwhile other strengths
            # contain a min-max interval whose only the min value is used (as the max of
            # one is the min of the following)
            if isinstance(dose, dict):
                dose = dose["min"]

            x = margin + i * barw / 5

            graph.append(Line(x, barh, x, barh + margin, stroke="grey"))
            graph.append(
                Text(
                    str(dose),
                    margin,
                    x,
                    barh + 1.5 * margin,
                    center=True,
                    font_family="sans-serif",
                    font_weight="bold",
                    fill="grey",
                )
            )

        path = self.get_graph_path(substance, roa["name"], "dose")

        return await self.render_to_file(graph, path)

    def render_duration_graph(self, roa: dict, substance: str):
        draw = Drawing(width=600, height=120)
        draw.save_png(self.get_graph_path(substance, roa["name"], "duration"))


class HarmReductionCog(Cog, name="Harm reduction module"):
    def __init__(self, bot):
        self.bot = bot
        self.tripsit = TripsitApi(bot.http_session)
        self.pnwiki = PNWikiApi(bot.http_session)

    async def alias_autocomplete(self, interaction: Interaction, query: str):
        names = await self.pnwiki.find_common_names(query)

        return [Choice(name=name, value=name) for name in names]

    @command(
        name="dose",
        description=_(
            "Display information about drug doses, ROAs, and effects duration."
        ),
    )
    @autocomplete(drug=alias_autocomplete)
    @rename(drug=_("drug"))
    async def dose(self, interaction: Interaction, drug: str):
        """`\\dose` command."""
        # ts_data = await self.tripsit.get_drug(drug)
        pw_data = await self.pnwiki.get_substance(drug)

        embed = (
            PsychonautWikiEmbed(
                title=localize_fmt(
                    "Dose information for {substance}", substance=pw_data["name"]
                ),
                # description=ts_data["properties"].get("summary", "None :/"),
            )
            # .add_field(
            #     name="💡 General advise",
            #     value=ts_data["properties"].get("general-advice", "None :/"),
            # )
            # .add_field(
            #     name="TripSit drug factsheet",
            #     value=f"[{ts_data['pretty_name']}]({TripsitApi.get_factsheet_url(drug)})",
            # )
        )

        files = [
            File(await DoseGraphRenderer().render_dose_graph(roa, drug))
            for roa in pw_data["roas"]
        ]

        await interaction.response.send_message(embed=embed, files=files)


setup = setup_cog(HarmReductionCog)
