from datetime import UTC, datetime
from random import choice
from secrets import compare_digest, token_urlsafe

import chess
from fastapi import HTTPException

from app.db.models.chess import ChessGameDB, ChessPlayerDB
from app.exception.base import UserDontFind
from app.exception.chess import (
    ChessChallengeError,
    ChessCheckmateError,
    ChessChoosePieceError,
    ChessFinishedError,
    ChessGameNotFoundError,
    ChessInCheckError,
    ChessKingInCheckError,
    ChessMoveError,
    ChessSquareError,
    ChessTurnError,
)
from app.logic.base import BaseLogic
from app.logic.chess_game import ChessGame
from app.validate.api.chess import (
    ChessAction,
    ChessBoardState,
    ChessColor,
    ChessHistory,
    ChessHistoryGame,
    ChessMoves,
    ChessParticipant,
    ChessPlayerCard,
    ChessPgn,
    ChessStatistics,
    ChessStoredBoard,
)


class ChessLogic:
    def chess_board(self, data: dict | None = None, selected: str | None = None) -> ChessBoardState:
        game = ChessGame.from_dict(data) if data is not None else ChessGame()
        outcome = game.outcome()
        captured_by_white, captured_by_black = game.captured_pieces()
        legal_moves = list(game.board.legal_moves)
        movable_squares = sorted({chess.square_name(move.from_square) for move in legal_moves})
        legal_squares = set()
        attacked_squares = set()
        if selected is not None:
            square = chess.parse_square(selected)
            attacked_squares.update(chess.square_name(target) for target in game.board.attacks(square))
            # Keep moves that look valid but expose the king clickable so the player sees why they fail.
            attacked_squares.update(
                chess.square_name(move.to_square) for move in game.board.pseudo_legal_moves
                if move.from_square == square
            )
            legal_squares.update(
                chess.square_name(move.to_square) for move in legal_moves if move.from_square == square
            )
        return ChessBoardState(
            game=game.to_dict(),
            squares=[[
                piece.symbol() if (piece := game.board.piece_at(chess.square(file, rank))) else None
                for file in range(8)
            ] for rank in range(7, -1, -1)],
            white_turn=game.turn,
            finished=outcome is not None,
            is_check=game.is_check(),
            is_checkmate=game.is_checkmate(),
            captured_by_white=captured_by_white,
            captured_by_black=captured_by_black,
            winner=outcome.winner if outcome else None,
            selected=selected,
            movable_squares=movable_squares,
            legal_squares=sorted(legal_squares),
            attacked_squares=sorted(attacked_squares - legal_squares),
        )

    def chess_select(self, data: dict, selected: str | None, square: str) -> ChessBoardState:
        if square not in chess.SQUARE_NAMES:
            raise ChessSquareError()
        game = ChessGame.from_dict(data)
        if game.is_checkmate():
            raise ChessCheckmateError()
        if game.outcome():
            raise ChessFinishedError()
        piece = game.board.piece_at(chess.parse_square(square))
        if selected:
            if selected == square:
                return self.chess_board(data)
        if piece and piece.color == game.turn:
            selected = square
        elif selected:
            uci = selected + square
            moves = game.legal_moves()
            if uci not in moves and uci + 'q' in moves:
                uci += 'q'
            if uci not in moves:
                if game.leaves_king_in_check(uci):
                    raise ChessInCheckError() if game.is_check() else ChessKingInCheckError()
                raise ChessMoveError()
            game.move(uci)
            selected = None
        else:
            raise ChessChoosePieceError()
        return self.chess_board(game.to_dict(), selected)


class StoredChessLogic(BaseLogic):
    chess = ChessLogic()

    async def _ensure_player(self) -> ChessPlayerDB:
        if not await self.dao.user.lock_inventories(self.user_id):
            raise UserDontFind()

        player = await self.dao.player.for_user(self.user_id)
        if player is None:
            player = await self.dao.player.add_dict({'user_id': self.user_id})

        chess_player = await self.dao.chess_player.find_one_or_none({'player_id': player.id})
        if chess_player is None:
            chess_player = await self.dao.chess_player.add_dict({'player_id': player.id})
        return chess_player

    async def start(self, opponent_user_id: int | None = None, *, challenge: bool = False) -> ChessStoredBoard:
        if opponent_user_id == self.user_id:
            raise ChessChallengeError('Нельзя вызвать себя на партию')
        if opponent_user_id is not None and not await self.dao.user.count({'id': opponent_user_id}):
            raise UserDontFind()

        chess_player = await self._ensure_player()
        board = self.chess.chess_board()
        game = await self.dao.chess_game.add_dict({
            'chess_player_id': chess_player.id,
            'opponent_user_id': opponent_user_id,
            'game': board.game.model_dump(),
            'status': 'pending' if challenge or opponent_user_id is not None else 'active',
            'invite_token': token_urlsafe(12) if challenge else None,
        })
        return await self._response(game, board)

    async def _owned(self, game_id: int, *, lock: bool = False) -> ChessGameDB:
        game = await self.dao.chess_game.owned(game_id, self.user_id, lock=lock)
        if game is None:
            raise ChessGameNotFoundError()
        return game

    async def _response(self, game: ChessGameDB, board: ChessBoardState | None = None) -> ChessStoredBoard:
        if board is None:
            board = self.chess.chess_board(game.game, game.selected)
        owner_id = await self.dao.chess_game.owner_id(game.id)
        people = {
            user_id: ChessParticipant(user_id=user_id, name=name or fullname or f'Игрок {user_id}', tg_id=tg_id)
            for user_id, name, tg_id, fullname in await self.dao.chess_game.participants(owner_id, game.opponent_user_id)
        }
        owner = people[owner_id]
        opponent = people.get(game.opponent_user_id)
        data = board.model_dump()
        pgn = None
        if game.status == 'finished':
            data.update(finished=True, winner=game.winner)
            pgn = self._pgn(game, owner, opponent)
        return ChessStoredBoard(
            **data, game_id=game.id, status=game.status, result=game.result,
            opponent_user_id=game.opponent_user_id, owner=owner, opponent=opponent,
            owner_is_white=game.owner_is_white, owner_color=game.owner_color,
            opponent_color=game.opponent_color, pgn=pgn,
            invite_token=game.invite_token if self.user_id == owner_id and game.status == 'pending' else None,
        )

    async def board(self, game_id: int) -> ChessStoredBoard:
        return await self._response(await self._owned(game_id))

    async def moves(self, game_id: int) -> ChessMoves:
        game = await self._owned(game_id)
        return ChessMoves(game_id=game_id, moves=ChessGame.from_dict(game.game).history)

    async def position(self, game_id: int, ply: int) -> ChessBoardState:
        game = await self._owned(game_id)
        moves = game.game['moves']
        if ply > len(moves):
            raise HTTPException(status_code=404, detail='Ход не найден')
        return self.chess.chess_board({'fen': game.game['fen'], 'moves': moves[:ply]})

    @staticmethod
    def _pgn(game: ChessGameDB, owner: ChessParticipant, opponent: ChessParticipant | None) -> str:
        white, black = (owner, opponent) if game.owner_is_white else (opponent, owner)
        result = '*'
        if game.status == 'finished':
            result = '1/2-1/2' if game.winner is None else '1-0' if game.winner else '0-1'
        return ChessGame.from_dict(game.game).to_pgn(
            White=white.name if white else owner.name, Black=black.name if black else owner.name,
            Result=result,
        )

    async def pgn(self, game_id: int) -> ChessPgn:
        game = await self._owned(game_id)
        board = await self._response(game)
        return ChessPgn(pgn=board.pgn or self._pgn(game, board.owner, board.opponent))

    async def join(self, game_id: int, token: str) -> ChessStoredBoard:
        game = await self.dao.chess_game.lock_game(game_id)
        if game is None or game.invite_token is None or not compare_digest(game.invite_token, token):
            raise ChessGameNotFoundError()
        owner_id = await self.dao.chess_game.owner_id(game.id)
        if self.user_id in (owner_id, game.opponent_user_id) and game.status != 'pending':
            return await self._response(game)
        if game.status != 'pending' or game.opponent_user_id not in (None, self.user_id):
            raise ChessChallengeError('Вызов уже закрыт')
        if self.user_id == owner_id:
            return await self._response(game)
        return await self._accept(game)

    async def _accept(self, game: ChessGameDB) -> ChessStoredBoard:
        await self._ensure_player()
        game.opponent_user_id = self.user_id
        game.status = 'choosing' if game.invite_token else 'active'
        await self.dao.flush()
        return await self._response(game)

    async def choose_color(self, game_id: int, color: ChessColor) -> ChessStoredBoard:
        game = await self._owned(game_id, lock=True)
        if game.status not in ('pending', 'choosing') or not game.invite_token:
            raise ChessChallengeError('Выбор цвета уже закрыт')
        owner_id = await self.dao.chess_game.owner_id(game.id)
        if self.user_id == owner_id:
            game.owner_color = color
        elif game.status == 'choosing':
            game.opponent_color = color
        else:
            raise ChessChallengeError('Сначала примите вызов')

        if game.status == 'choosing' and game.owner_color and game.opponent_color:
            if game.owner_color == game.opponent_color:
                game.owner_is_white = choice((True, False))
            elif game.owner_color == 'random':
                game.owner_is_white = game.opponent_color == 'black'
            else:
                game.owner_is_white = game.owner_color == 'white'
            game.status = 'active'
        await self.dao.flush()
        return await self._response(game)

    async def select(self, game_id: int, square: str) -> ChessStoredBoard:
        game = await self._owned(game_id, lock=True)
        self._require_active(game)
        await self._check_turn(game)
        board = self.chess.chess_select(game.game, game.selected, square)
        game.game = board.game.model_dump()
        game.selected = board.selected
        if board.finished:
            result = ChessGame.from_dict(game.game).outcome().termination.name.lower()
            self._finish(game, result, board.winner)
        await self.dao.flush()
        return await self._response(game, board)

    @staticmethod
    def _require_active(game: ChessGameDB) -> None:
        if game.status in ('pending', 'choosing'):
            raise ChessChallengeError('Партия ещё не началась')
        if game.status != 'active':
            raise ChessFinishedError()

    @staticmethod
    def _finish(game: ChessGameDB, result: str, winner: bool | None) -> None:
        game.status = 'finished'
        game.result = result
        game.winner = winner
        game.finished_at = datetime.now(UTC).replace(tzinfo=None)

    async def _check_turn(self, game: ChessGameDB) -> None:
        if game.opponent_user_id is None:
            return
        owner_id = await self.dao.chess_game.owner_id(game.id)
        white_turn = ChessGame.from_dict(game.game).turn
        if self.user_id != (owner_id if white_turn == game.owner_is_white else game.opponent_user_id):
            raise ChessTurnError()

    async def action(self, game_id: int, action: ChessAction) -> ChessStoredBoard:
        game = await self._owned(game_id, lock=True)
        owner_id = await self.dao.chess_game.owner_id(game.id)
        if action in ('accept', 'decline', 'cancel'):
            if action == 'accept' and game.status in ('choosing', 'active') and self.user_id == game.opponent_user_id:
                return await self._response(game)
            if game.status != 'pending' and not (action == 'cancel' and game.status == 'choosing'):
                raise ChessChallengeError()
            if action == 'cancel':
                if self.user_id != owner_id:
                    raise ChessChallengeError()
                game.status = 'cancelled'
            else:
                if self.user_id != game.opponent_user_id:
                    raise ChessChallengeError()
                if action == 'accept':
                    return await self._accept(game)
                game.status = 'declined'
            game.finished_at = datetime.now(UTC).replace(tzinfo=None)
        else:
            self._require_active(game)
            if action == 'choose':
                await self._check_turn(game)
            game.selected = None
            if action == 'resign':
                if game.opponent_user_id:
                    winner = (self.user_id == owner_id) != game.owner_is_white
                else:
                    winner = not ChessGame.from_dict(game.game).turn
                self._finish(game, 'resignation', winner)
        await self.dao.flush()
        return await self._response(game)

    async def statistics(self) -> ChessStatistics:
        games = await self.dao.chess_game.for_user(self.user_id)
        return ChessStatistics(
            games_started=len(games), games_finished=sum(g.status == 'finished' for g in games),
            active=sum(g.status == 'active' for g in games),
            checkmates=sum(g.result == 'checkmate' for g in games),
            resignations=sum(g.result == 'resignation' for g in games),
            draws=sum(g.status == 'finished' and g.winner is None for g in games),
            moves=sum(len(g.game['moves']) for g in games),
        )

    async def player_card(self) -> ChessPlayerCard:
        people = await self.dao.chess_game.participants(self.user_id)
        if not people:
            raise UserDontFind()
        user_id, name, tg_id, fullname = people[0]
        return ChessPlayerCard(
            player=ChessParticipant(user_id=user_id, name=name or fullname or f'Игрок {user_id}', tg_id=tg_id),
            statistics=await self.statistics(),
        )

    async def history(self, page: int, per_page: int) -> ChessHistory:
        games, count = await self.dao.chess_game.history(self.user_id, page, per_page)
        owner_ids = await self.dao.chess_game.owner_ids([record.id for record in games])
        entries = []
        for record in games:
            game = ChessGame.from_dict(record.game)
            captured_by_white, captured_by_black = game.captured_pieces()
            entries.append(ChessHistoryGame(
                game_id=record.id, started_at=record.created_at, finished_at=record.finished_at,
                status=record.status, result=record.result, winner=record.winner, game=record.game,
                current_fen=game.fen, half_moves=len(game.history),
                captured_by_white=captured_by_white, captured_by_black=captured_by_black,
                owner_user_id=owner_ids.get(record.id), opponent_user_id=record.opponent_user_id,
                owner_is_white=record.owner_is_white,
            ))
        return ChessHistory(games=entries, page=page, per_page=per_page, count=count)
