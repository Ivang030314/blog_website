from flask import Flask, render_template, request, redirect, url_for
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user

app = Flask(__name__)
app.config['SECRET_KEY'] = 'replace_with_a_random_secret_key'

login_manager = LoginManager(app)
login_manager.login_view = 'login'

connection = sqlite3.connect("sqlite.db", check_same_thread=False)
cursor = connection.cursor()

class User(UserMixin):
    def __init__(self, id, username, password_hash):
        self.id = id
        self.username = username
        self.password_hash = password_hash

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

@login_manager.user_loader
def load_user(user_id):
    user = cursor.execute(
        'SELECT * FROM user WHERE id = ?', (user_id,)
    ).fetchone()

    if user is not None:
        return User(user[0], user[1], user[2])
    return None

@app.route("/add/", methods=['GET', 'POST'])
@login_required
def add_post():
    if request.method == 'POST':
        title = request.form['title'].strip()
        content = request.form['content'].strip()

        if not title or not content:
            return render_template(
                'add_post.html',
                message='Fields cannot be empty'
            )

        cursor.execute(
            'INSERT INTO post (title, content, author_id) VALUES (?, ?, ?)',
            (title, content, current_user.id)
        )
        connection.commit()
        return redirect(url_for('index'))

    return render_template('add_post.html')

@app.route('/post/<int:post_id>')
def post(post_id):
    result = cursor.execute(
        'SELECT * FROM post WHERE id = ?', (post_id,)
    ).fetchone()

    if result is None:
        return 'Post not found', 404

    post_dict = {
        'id': result[0],
        'title': result[1],
        'content': result[2],
        'author_id': result[3]
    }
    return render_template('post.html', post=post_dict)

@app.route('/edit/<int:post_id>', methods=['GET', 'POST'])
@login_required
def edit_post(post_id):
    result = cursor.execute(
        'SELECT * FROM post WHERE id = ?', (post_id,)
    ).fetchone()

    if result is None:
        return 'Post not found', 404
    if int(result[3]) != int(current_user.id):
        return 'You can only edit your own posts', 403

    post_dict = {
        'id': result[0],
        'title': result[1],
        'content': result[2],
        'author_id': result[3]
    }

    if request.method == 'POST':
        title = request.form['title'].strip()
        content = request.form['content'].strip()

        if not title or not content:
            return render_template(
                'edit_post.html',
                post=post_dict,
                message='Fields cannot be empty'
            )

        cursor.execute(
            'UPDATE post SET title = ?, content = ? WHERE id = ?',
            (title, content, post_id)
        )
        connection.commit()
        return redirect(url_for('post', post_id=post_id))
    return render_template('edit_post.html', post=post_dict)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']

        if not username or not password:
            return render_template(
                'register.html',
                message='Username and password are required'
            )

        password_hash = generate_password_hash(password)

        try:
            cursor.execute(
                'INSERT INTO user (username, password_hash) VALUES (?, ?)',
                (username, password_hash)
            )
            connection.commit()
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            return render_template(
                'register.html',
                message='Username already exists!'
            )

    return render_template('register.html')

@app.route('/delete/<int:post_id>', methods=['POST'])
@login_required
def delete_post(post_id):
    post = cursor.execute(
        'SELECT * FROM post WHERE id = ?', (post_id,)
    ).fetchone()

    if post is None:
        return 'Post not found', 404

    if int(post[3]) != int(current_user.id):
        return 'You can only delete your own posts', 403

    cursor.execute('DELETE FROM like WHERE post_id = ?', (post_id,))
    cursor.execute('DELETE FROM post WHERE id = ?', (post_id,))
    connection.commit()
    return redirect(url_for('index'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        user = cursor.execute(
            'SELECT * FROM user WHERE username = ?', (username,)
        ).fetchone()

        if user and User(user[0], user[1], user[2]).check_password(password):
            login_user(User(user[0], user[1], user[2]))
            return redirect(url_for('index'))

        return render_template(
            'login.html',
            message='Invalid username or password'
        )
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route("/")
def index():
    cursor.execute(''' SELECT post.id, post.title, post.content, post.author_id,
                        user.username, COUNT(like.id) AS likes FROM post
                        JOIN user ON post.author_id = user.id
                        left JOIN like ON post.id = like.post_id
                        GROUP BY post.id, post.title, post.content,
                        post.author_id, user.username ''')
    result = cursor.fetchall()
    posts = []
    for post in reversed(result):
        posts.append({'id': post[0], 'title': post[1], 'content': post[2],
                      'author_id': post[3], 'username': post[4], 'likes': post[5]})
        if current_user.is_authenticated:
            cursor.execute(
                'SELECT post_id FROM like WHERE user_id = ?', (current_user.id, )
            )
            likes_result = cursor.fetchall()
            liked_posts = []
            for like in likes_result:
                liked_posts.append(like[0])
            posts[-1]['liked_posts'] = liked_posts
    context = {'posts': posts}
    return render_template('blog.html', **context)

def user_is_liking(user_id, post_id):
    like = cursor.execute(
        'SELECT * FROM like WHERE user_id = ? AND post_id = ?',
        (user_id, post_id)
    ).fetchone()
    return bool(like)

@app.route('/like/<int:post_id>', methods=['POST'])
@login_required
def like_post(post_id):
    post = cursor.execute(
        'SELECT * FROM post WHERE id = ?', (post_id,)
    ).fetchone()

    if post is None:
        return 'Post not found', 404

    if user_is_liking(current_user.id, post_id):
        cursor.execute(
            'DELETE FROM like WHERE user_id = ? AND post_id = ?',
            (current_user.id, post_id)
        )
    else:
        cursor.execute(
            'INSERT INTO like (user_id, post_id) VALUES (?, ?)',
            (current_user.id, post_id)
        )
    connection.commit()
    return redirect(url_for('index'))

if __name__ == "__main__":
    app.run(debug=True)
