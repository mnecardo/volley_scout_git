from core.coach_summary import build_coach_summary


@scouting_bp.route("/")
def home_menu():
    teams = load_configured_teams()
    selected_code = request.args.get("team")
    if selected_code:
        set_active_team_code(selected_code)
    team = load_team(selected_code)
    summary = build_coach_summary()
    return render_template(
        "menu.html",
        team=team,
        teams=teams,
        summary=summary,
        coach=summary["coach"],
    )