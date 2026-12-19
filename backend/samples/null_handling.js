function firstName(user) {
  return user.profile.name.toUpperCase();
}

console.log(firstName({}));
