import random
from typing import Optional
from discord.ext import commands


class Stats(commands.Cog):
    """
    Ког для бросков характеристик персонажа (4d6 drop lowest).
    """

    def __init__(self, bot):
        self.bot = bot

    @staticmethod
    def calc_modifier(score: int) -> int:
        """Стандартный модификатор характеристики D&D: (score - 10) // 2"""
        return (score - 10) // 2

    @staticmethod
    def roll_single_4d6_raw() -> tuple[int, list[int], int]:
        """
        Честный бросок 4d6 с отбросом наименьшего значения.
        Возвращает: (сумма_трех_лучших, [все_4_кубика_отсортированные], отброшенный_кубик)
        """
        dice = [random.randint(1, 6) for _ in range(4)]
        dice.sort(reverse=True)
        dropped = dice[-1]
        kept = dice[:-1]
        total = sum(kept)
        return total, dice, dropped

    @staticmethod
    def format_roll(dice: list[int], total: int) -> str:
        """
        Форматирование вывода кубиков: 3 лучших и вычеркнутый наименьший.
        Пример: [6, 5, 4, ~~1~~] = **15** (мод: +2)
        """
        kept = dice[:-1]
        dropped = dice[-1]
        mod = (total - 10) // 2
        mod_str = f"{mod:+d}" if mod != 0 else "0"
        dice_display = ", ".join(map(str, kept)) + f", ~~{dropped}~~"
        return f"[{dice_display}] = **{total}** (мод: {mod_str})"

    @commands.command(name="stats", aliases=["stat", "rollstats", "характеристики", "статы"])
    async def roll_stats(self, ctx, count: Optional[int] = None):
        """
        Бросок характеристик персонажа (4d6 drop lowest).
        Примеры:
        !stats       - бросить стандартный набор из 6 характеристик
        !stats 4     - бросить 4 характеристики
        !stat        - бросить 1 характеристику
        """
        if count is None:
            invoked = (ctx.invoked_with or "").lower()
            count = 1 if invoked == "stat" else 6

        if count < 1 or count > 10:
            await ctx.reply("Количество характеристик должно быть от 1 до 10.", mention_author=False)
            return

        stats = [self.roll_single_4d6_raw() for _ in range(count)]
        author_name = ctx.author.display_name

        if count == 1:
            total, dice, _ = stats[0]
            roll_line = self.format_roll(dice, total)
            response = f"**Бросок характеристики** для {author_name}:\n{roll_line}"
        else:
            lines = [f"**Бросок характеристик** для {author_name}:"]
            for i, (total, dice, _) in enumerate(stats, 1):
                lines.append(f"**{i}.** {self.format_roll(dice, total)}")
            response = "\n".join(lines)

        await ctx.reply(response, mention_author=False)


async def setup(bot):
    await bot.add_cog(Stats(bot))
